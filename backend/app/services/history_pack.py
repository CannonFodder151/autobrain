"""Read-only, expiring, revocable shareable history packs (AUT-1666).

Security controls implemented here (AUT-1665 review):
- 256-bit opaque token (`secrets.token_urlsafe(32)`); only SHA-256 hash stored.
- Token lookup hashed + constant-time confirmation; uniform 404 for unknown,
  expired and revoked tokens.
- Route-level fail-closed rate limits (public: IP 30/min + token 10/min;
  create: user 10/hour), active-pack cap and per-vehicle generation lock.
- MinIO key `history-packs/{pack_id}.{ext}` independent of token; bytes are
  streamed through the API only after the token/state check.
- Separate allowlist serializer excludes owner PII, VIN, receipt images,
  notes, workshop/description free text and internal keys by default.
- Minimal access logging: pack_id/event/outcome only (no token, no IP).
"""

import asyncio
import csv
import hashlib
import hmac
import io
import json
import secrets
import time
import uuid
import zipfile
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from redis.asyncio import Redis
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import get_logger
from app.core.storage import delete_object, get_minio, get_object, upload_object
from app.models.history_pack import HistoryPack
from app.models.service import ServiceRecord
from app.models.user import User
from app.models.vehicle import Vehicle

logger = get_logger(__name__)

SCHEMA_VERSION = "history-pack-v1"
CONSENT_POLICY_VERSION = "history-pack-consent-v1"
OBJECT_PREFIX = "history-packs/"
MAX_RECORDS = 500
MAX_BYTES = 20 * 1024 * 1024
ACTIVE_PACK_CAP = 3
CREATE_LIMIT_PER_HOUR = 10
PUBLIC_IP_LIMIT_PER_MINUTE = 30
PUBLIC_TOKEN_LIMIT_PER_MINUTE = 10
GENERATION_LOCK_SECONDS = 120

def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

def generate_token() -> tuple[str, str]:
    raw = secrets.token_urlsafe(32)
    return raw, hash_token(raw)

def _utcnow() -> datetime:
    return datetime.now(timezone.utc)

def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)

def _iso(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return _as_utc(value).isoformat().replace("+00:00", "Z")
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)

def _vehicle_label(vehicle: Vehicle, included_fields: list[str]) -> str:
    make_model = f"{vehicle.make or ''} {vehicle.model or ''}".strip()
    if "nickname" in included_fields and vehicle.nickname:
        return vehicle.nickname
    return make_model or "Vehicle"

def build_pack_payload(
    vehicle: Vehicle,
    records: list[ServiceRecord],
    generated_at: datetime,
    included_fields: list[str] | None = None,
) -> dict:
    """Allowlist serializer: never pass raw ORM objects/export payloads through."""
    included = set(included_fields or [])
    vehicle_meta: dict = {"label": _vehicle_label(vehicle, list(included))}
    if "rego" in included and vehicle.rego:
        vehicle_meta["rego"] = vehicle.rego

    items_out = []
    for record in records:
        items_out.append(
            {
                "id": record.id,
                "status": record.status,
                "service_date": _iso(record.service_date),
                "completed_date": _iso(record.completed_date),
                "created_at": _iso(record.created_at),
                "odometer_km": record.odometer_km,
                "service_type": record.service_type,
                "cost": record.cost,
                "currency": record.currency,
                "next_due_km": record.next_due_km,
                "next_due_date": _iso(record.next_due_date),
                "items": [
                    {
                        "name": item.name,
                        "quantity": item.quantity,
                        "unit_cost": item.unit_cost,
                        "kind": item.kind,
                        "part_no": item.part_no,
                    }
                    for item in (record.items or [])
                ],
            }
        )

    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": _iso(generated_at),
        "vehicle": vehicle_meta,
        "records": items_out,
    }

def _items_text(items: list[dict]) -> str:
    parts = []
    for item in items:
        label = item.get("name") or ""
        if item.get("part_no"):
            label += f" [{item['part_no']}]"
        if item.get("quantity") and item["quantity"] != 1:
            label += f" x{item['quantity']}"
        if label:
            parts.append(label)
    return "; ".join(parts)

def _render_pdf(payload: dict) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=28, rightMargin=28, topMargin=28, bottomMargin=28)
    styles = getSampleStyleSheet()
    title = f"Service History — {payload['vehicle']['label']}"
    story = [Paragraph(_xml(title), styles["Title"]), Spacer(1, 8)]
    footer = f"Generated {payload['generated_at']} · schema {payload['schema_version']}"
    story.append(Paragraph(_xml(footer), styles["BodyText"]))
    if payload["vehicle"].get("rego"):
        story.append(Paragraph(_xml(f"Rego: {payload['vehicle']['rego']}"), styles["BodyText"]))
    story.append(Spacer(1, 12))

    def cell(text) -> Paragraph:
        return Paragraph(_xml("" if text is None else str(text)), styles["BodyText"])

    header = ["Date", "Odometer (km)", "Type", "Status", "Cost", "Items"]
    rows = [header] + [
        [
            _iso(r.get("service_date")) or "",
            r.get("odometer_km"),
            r.get("service_type") or "",
            r.get("status") or "",
            f"{float(r.get('cost') or 0):,.2f} {r.get('currency') or ''}".strip(),
            _items_text(r.get("items") or []),
        ]
        for r in payload["records"]
    ]
    table = Table([[cell(c) for c in row] for row in rows], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f2937")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f3f4f6")]),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(table)
    doc.build(story)
    return buf.getvalue()

def _xml(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

def render_pack(payload: dict, fmt: str) -> tuple[bytes, str]:
    if fmt == "pdf":
        return _render_pdf(payload), "application/pdf"
    manifest = json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "service_date", "completed_date", "created_at", "odometer_km",
                     "service_type", "status", "cost", "currency", "next_due_km",
                     "next_due_date", "items"])
    for r in payload["records"]:
        writer.writerow([
            r.get("id"), r.get("service_date"), r.get("completed_date"), r.get("created_at"),
            r.get("odometer_km"), r.get("service_type"), r.get("status"), r.get("cost"),
            r.get("currency"), r.get("next_due_km"), r.get("next_due_date"),
            _items_text(r.get("items") or []),
        ])
    csv_bytes = buf.getvalue().encode("utf-8")
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("manifest.json", manifest)
        zf.writestr("service-history.csv", csv_bytes)
    return out.getvalue(), "application/zip"

# --- rate limiting / locks (route-level, fail-closed) ---

def _redis() -> Redis:
    return Redis.from_url(settings.REDIS_URL, decode_responses=True)

async def _bump(key: str, ttl: int) -> int:
    r = _redis()
    try:
        pipe = r.pipeline()
        pipe.incr(key)
        pipe.expire(key, ttl)
        return int((await pipe.execute())[0])
    finally:
        await r.aclose()

async def _enforce_counter(key: str, limit: int, window: int) -> None:
    now = int(time.time())
    bucket = now // window
    try:
        current = await _bump(f"{key}:{bucket}", window)
    except Exception as exc:
        logger.warning("history_pack_rate_limit_unavailable", error=str(exc))
        raise HTTPException(status_code=503, detail="Rate limiter unavailable") from exc
    if current > limit:
        retry_after = window - (now % window)
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded. Please slow down.",
            headers={"Retry-After": str(retry_after)},
        )

async def enforce_public_rate_limit(ip: str, token_hash: str) -> None:
    await _enforce_counter(f"history_pack:rl:ip:{ip}", PUBLIC_IP_LIMIT_PER_MINUTE, 60)
    await _enforce_counter(
        f"history_pack:rl:tok:{token_hash[:16]}", PUBLIC_TOKEN_LIMIT_PER_MINUTE, 60
    )

async def enforce_create_rate_limit(user_id: str) -> None:
    await _enforce_counter(f"history_pack:create:{user_id}", CREATE_LIMIT_PER_HOUR, 3600)

@asynccontextmanager
async def vehicle_generation_lock(vehicle_id: str):
    key = f"history_pack:lock:{vehicle_id}"
    lock_val = uuid.uuid4().hex
    r = _redis()
    acquired = False
    try:
        try:
            acquired = bool(await r.set(key, lock_val, nx=True, ex=GENERATION_LOCK_SECONDS))
        except Exception as exc:
            logger.warning("history_pack_lock_unavailable", error=str(exc))
            raise HTTPException(status_code=503, detail="Rate limiter unavailable") from exc
        if not acquired:
            raise HTTPException(status_code=409, detail="A history pack is already being generated for this vehicle")
        yield
    finally:
        try:
            if acquired:
                current = await r.get(key)
                if current == lock_val:
                    await r.delete(key)
        except Exception:
            pass
        await r.aclose()

# --- lifecycle helpers ---

async def active_pack_count(db: AsyncSession, vehicle_id: str) -> int:
    now = _utcnow()
    rows = await db.scalars(
        select(HistoryPack.id).where(
            HistoryPack.vehicle_id == vehicle_id,
            HistoryPack.revoked_at.is_(None),
            HistoryPack.expires_at > now,
        )
    )
    return len(list(rows))

async def record_access_event(pack_id: str, action: str, outcome: str) -> None:
    logger.info("history_pack_event", pack_id=pack_id, action=action, outcome=outcome)

async def create_history_pack(
    db: AsyncSession,
    vehicle: Vehicle,
    user: User,
    *,
    expires_in_hours: int,
    fmt: str,
    include_fields: list[str],
    confirmed: bool,
) -> tuple[HistoryPack, str]:
    await enforce_create_rate_limit(user.id)
    if await active_pack_count(db, vehicle.id) >= ACTIVE_PACK_CAP:
        raise HTTPException(
            status_code=409,
            detail=f"Active history pack limit reached ({ACTIVE_PACK_CAP} per vehicle)",
        )

    async with vehicle_generation_lock(vehicle.id):
        records = list(
            (await db.scalars(
                select(ServiceRecord)
                .where(ServiceRecord.vehicle_id == vehicle.id, ServiceRecord.status == "completed")
                .order_by(ServiceRecord.service_date.desc())
            )).all()
        )
        if len(records) > MAX_RECORDS:
            raise HTTPException(
                status_code=422,
                detail=f"Too many service records for a history pack (max {MAX_RECORDS})",
            )

        generated_at = _utcnow()
        packed_fields = list(include_fields) if confirmed else []
        payload = build_pack_payload(vehicle, records, generated_at, packed_fields)
        content, content_type = render_pack(payload, fmt)
        if len(content) > MAX_BYTES:
            raise HTTPException(status_code=413, detail="History pack exceeds maximum size")

        raw_token, token_hash = generate_token()
        pack_id = str(uuid.uuid4())
        ext = "pdf" if fmt == "pdf" else "zip"
        object_key = f"{OBJECT_PREFIX}{pack_id}.{ext}"
        expires_at = generated_at + timedelta(hours=expires_in_hours)

        await upload_object(object_key, content, content_type)
        pack = HistoryPack(
            id=pack_id,
            vehicle_id=vehicle.id,
            user_id=user.id,
            token_hash=token_hash,
            object_key=object_key,
            format=fmt,
            content_type=content_type,
            size_bytes=len(content),
            record_count=len(records),
            schema_version=SCHEMA_VERSION,
            included_fields=packed_fields or None,
            consent_at=generated_at if packed_fields else None,
            consent_policy_version=CONSENT_POLICY_VERSION if packed_fields else None,
            created_at=generated_at,
            expires_at=expires_at,
        )
        db.add(pack)
        try:
            await db.commit()
        except Exception:
            await db.rollback()
            try:
                await delete_object(object_key)
            except Exception:
                pass
            raise
        await db.refresh(pack)
        await record_access_event(pack.id, "created", "ok")
        return pack, raw_token

def _is_live(pack: HistoryPack, now: datetime) -> bool:
    if pack.revoked_at is not None:
        return False
    expires_at = _as_utc(pack.expires_at)
    return bool(expires_at and expires_at > now)

async def get_live_pack_by_token(db: AsyncSession, raw_token: str) -> HistoryPack | None:
    # Hash lookup + constant-time confirmation; same 404 path for unknown/expired/revoked.
    token_hash = hash_token(raw_token)
    pack = await db.scalar(select(HistoryPack).where(HistoryPack.token_hash == token_hash))
    if pack is None:
        hmac.compare_digest(token_hash, "0" * 64)
        return None
    if not hmac.compare_digest(pack.token_hash, token_hash):
        return None
    if not _is_live(pack, _utcnow()):
        return None
    return pack

async def revoke_history_pack(db: AsyncSession, vehicle_id: str, pack_id: str) -> bool:
    pack = await db.scalar(
        select(HistoryPack).where(HistoryPack.id == pack_id, HistoryPack.vehicle_id == vehicle_id)
    )
    if pack is None:
        raise HTTPException(status_code=404, detail="Not found")
    if pack.revoked_at is None:
        pack.revoked_at = _utcnow()
        await db.commit()
        await record_access_event(pack.id, "revoked", "ok")
    try:
        await delete_object(pack.object_key)
    except Exception as exc:
        logger.warning("history_pack_object_delete_failed", pack_id=pack.id, error=str(exc))
    return True

async def purge_vehicle_packs(db: AsyncSession, vehicle_id: str) -> list[str]:
    keys = list(
        (await db.scalars(
            select(HistoryPack.object_key).where(HistoryPack.vehicle_id == vehicle_id)
        )).all()
    )
    await db.execute(delete(HistoryPack).where(HistoryPack.vehicle_id == vehicle_id))
    await db.commit()
    for key in keys:
        try:
            await delete_object(key)
        except Exception as exc:
            logger.warning("history_pack_object_delete_failed", key=key, error=str(exc))
    return keys

async def purge_expired_history_packs(db: AsyncSession) -> dict:
    now = _utcnow()
    rows = list(
        (await db.scalars(
            select(HistoryPack).where(
                (HistoryPack.expires_at <= now) | (HistoryPack.revoked_at.is_not(None))
            )
        )).all()
    )
    deleted = 0
    for pack in rows:
        try:
            await delete_object(pack.object_key)
        except Exception as exc:
            logger.warning("history_pack_purge_object_failed", pack_id=pack.id, error=str(exc))
        await db.delete(pack)
        deleted += 1
    await db.flush()
    await db.commit()

    live_keys = set(
        (await db.scalars(select(HistoryPack.object_key))).all()
    )
    orphans = 0
    try:
        client = get_minio()
        objects = await asyncio.to_thread(
            lambda: list(client.list_objects(settings.MINIO_BUCKET, prefix=OBJECT_PREFIX))
        )
        for obj in objects:
            name = obj.object_name
            if name.endswith("/") or name in live_keys:
                continue
            try:
                await delete_object(name)
                orphans += 1
            except Exception as exc:
                logger.warning("history_pack_orphan_delete_failed", error=str(exc))
    except Exception as exc:
        logger.warning("history_pack_orphan_list_failed", error=str(exc))
    logger.info("history_pack_purge_done", deleted=deleted, orphans=orphans)
    return {"deleted": deleted, "orphans_deleted": orphans}
