"""Unified ingestion routes: duplicate hints + CSV preview/commit."""

from datetime import date

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_write
from app.db.session import get_db
from app.models.fuel import FuelLog
from app.models.service import ServiceRecord
from app.models.user import User
from app.services import fuel as fuel_svc
from app.services.events import add_event
from app.services.ingestion import (
    FUEL_COLUMNS,
    FUEL_REQUIRED,
    KINDS,
    MAX_CSV_BYTES,
    MAX_CSV_ROWS,
    SERVICE_COLUMNS,
    SERVICE_REQUIRED,
    TEMPLATES,
    duplicate_hints,
    parse_csv,
    ref_dt,
    validate_row,
)
from app.services.odometer import sync_odometer
from app.services.ownership import get_accessible_vehicle
from app.services.service_records import (
    finalize_service_side_effects,
    queue_due_notification,
)
from app.workers.tasks import queue_embedding

router = APIRouter(prefix="/vehicles/{vehicle_id}", tags=["ingestion"])

def _check_kind(kind: str) -> str:
    if kind not in KINDS:
        raise HTTPException(status_code=422, detail="kind must be 'service' or 'fuel'")
    return kind

def _kind_meta(kind: str) -> dict:
    return {
        "kind": kind,
        "columns": SERVICE_COLUMNS if kind == "service" else FUEL_COLUMNS,
        "required_columns": sorted(SERVICE_REQUIRED if kind == "service" else FUEL_REQUIRED),
        "max_rows": MAX_CSV_ROWS,
        "max_bytes": MAX_CSV_BYTES,
    }

@router.get("/ingestion/duplicates")
async def get_duplicate_hints(
    vehicle_id: str,
    kind: str,
    date: date,
    total: float | None = None,
    odometer_km: int | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    """Return possible duplicate records (hints only, never blocks saves)."""
    _check_kind(kind)
    await get_accessible_vehicle(db, vehicle_id, user)
    candidates = await duplicate_hints(
        db, vehicle_id, kind, when=date, total=total, odometer_km=odometer_km
    )
    return {"kind": kind, "date": date.isoformat(), "candidates": candidates}

@router.get("/import/{kind}/template")
async def import_template(
    vehicle_id: str,
    kind: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    _check_kind(kind)
    await get_accessible_vehicle(db, vehicle_id, user)
    return {**_kind_meta(kind), **TEMPLATES[kind]}

async def _preview_row(
    db: AsyncSession, vehicle_id: str, kind: str, row_no: int, raw: dict
) -> dict:
    data, errors = validate_row(kind, raw)
    hints: list[dict] = []
    if kind == "service":
        d_str, total, odo = data.get("service_date"), data.get("cost"), data.get("odometer_km")
    else:
        d_str, total, odo = data.get("fill_date"), data.get("total_cost"), data.get("odometer_km")
    if d_str:
        hints = await duplicate_hints(
            db,
            vehicle_id,
            kind,
            when=date.fromisoformat(d_str),
            total=total,
            odometer_km=odo,
        )
    return {
        "row": row_no,
        "row_number": row_no,
        "data": data,
        "errors": errors,
        "valid": not errors,
        "duplicate_hints": hints,
        "duplicates": hints,
    }

@router.post("/import/{kind}/preview")
async def preview_import(
    vehicle_id: str,
    kind: str,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> dict:
    """Parse + validate a CSV and return parsed rows, errors and duplicate hints. No DB writes."""
    _check_kind(kind)
    await get_accessible_vehicle(db, vehicle_id, user)
    data = await file.read(MAX_CSV_BYTES + 1)
    if len(data) > MAX_CSV_BYTES:
        raise HTTPException(
            status_code=413, detail=f"CSV too large (max {MAX_CSV_BYTES // 1024} KB)"
        )
    try:
        headers, rows = parse_csv(kind, data)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    meta = _kind_meta(kind)
    preview_rows = [
        await _preview_row(db, vehicle_id, kind, row_no, raw)
        for row_no, raw, _ in rows
    ]
    template = ",".join(meta["columns"])
    row_errors = [
        {"row": r["row"], "message": "; ".join(r["errors"])}
        for r in preview_rows
        if r["errors"]
    ]
    return {
        **meta,
        "template": template,
        "headers": headers,
        "total_rows": len(preview_rows),
        "valid_rows": sum(1 for r in preview_rows if r["valid"]),
        "rows": preview_rows,
        "errors": row_errors,
    }

def _unwrap_rows(items: list) -> list[tuple[int, dict]]:
    out: list[tuple[int, dict]] = []
    for idx, row in enumerate(items, start=1):
        if not isinstance(row, dict):
            raise HTTPException(status_code=422, detail=f"Row {idx} must be an object")
        if isinstance(row.get("data"), dict) and set(row.keys()) <= {
            "row", "data", "errors", "valid", "duplicate_hints"
        }:
            out.append((int(row.get("row") or idx), {k: v for k, v in row["data"].items()}))
        else:
            out.append((idx, row))
    return out

async def _read_commit_rows(request: Request, kind: str) -> list[tuple[int, dict]]:
    ctype = (request.headers.get("content-type") or "").lower()
    if ctype.startswith("multipart/form-data") or ctype.startswith(
        "application/x-www-form-urlencoded"
    ):
        try:
            form = await request.form()
        except Exception as exc:
            raise HTTPException(status_code=422, detail="Invalid form upload") from exc
        upload = form.get("file") or form.get("csv")
        if upload is None:
            raise HTTPException(status_code=422, detail="CSV file field 'file' is required")
        if isinstance(upload, UploadFile):
            data = await upload.read(MAX_CSV_BYTES + 1)
        elif hasattr(upload, "read"):
            data = await upload.read(MAX_CSV_BYTES + 1)
        else:
            data = str(upload).encode()
        if len(data) > MAX_CSV_BYTES:
            raise HTTPException(
                status_code=413, detail=f"CSV too large (max {MAX_CSV_BYTES // 1024} KB)"
            )
        try:
            _, rows = parse_csv(kind, data)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return [(row_no, raw) for row_no, raw, _ in rows]

    if ctype.startswith("application/json"):
        try:
            body = await request.json()
        except Exception as exc:
            raise HTTPException(status_code=422, detail="Invalid JSON body") from exc
        if isinstance(body, list):
            items = body
        elif isinstance(body, dict) and isinstance(body.get("rows"), list):
            items = body["rows"]
        else:
            raise HTTPException(
                status_code=422, detail="JSON body must be {'rows': [...]} or a list of rows"
            )
        if len(items) > MAX_CSV_ROWS:
            raise HTTPException(
                status_code=422, detail=f"Too many rows (max {MAX_CSV_ROWS})"
            )
        return _unwrap_rows(items)

    raise HTTPException(
        status_code=415,
        detail="Send multipart CSV (field 'file') or application/json {'rows': [...]}",
    )

@router.post("/import/{kind}/commit")
async def commit_import(
    vehicle_id: str,
    kind: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> dict:
    """Create valid, non-duplicate rows; skip invalid/duplicate rows with per-row errors."""
    _check_kind(kind)
    vehicle = await get_accessible_vehicle(db, vehicle_id, user)
    raw_rows = await _read_commit_rows(request, kind)

    created: list[dict] = []
    skipped: list[dict] = []
    created_ids: list[str] = []
    service_ids_to_embed: list[str] = []

    for row_no, raw in raw_rows:
        data, errors = validate_row(kind, raw)
        if errors:
            skipped.append({
                "row": row_no, "data": data, "errors": errors, "duplicate_hints": [],
            })
            continue

        if kind == "service":
            d = date.fromisoformat(data["service_date"])
            hints = await duplicate_hints(
                db, vehicle_id, "service", when=d,
                total=data["cost"], odometer_km=data["odometer_km"],
            )
        else:
            d = date.fromisoformat(data["fill_date"])
            hints = await duplicate_hints(
                db, vehicle_id, "fuel", when=d,
                total=data["total_cost"], odometer_km=data["odometer_km"],
            )
        if hints:
            skipped.append({
                "row": row_no,
                "data": data,
                "errors": ["Possible duplicate of an existing record"],
                "duplicate_hints": hints,
            })
            continue

        if kind == "service":
            record = ServiceRecord(
                vehicle_id=vehicle_id,
                service_date=d,
                odometer_km=data["odometer_km"],
                service_type=data["service_type"],
                description=data["description"],
                workshop=data["workshop"],
                cost=data["cost"],
                currency=data["currency"],
                notes=data["notes"],
                status="completed",
                completed_date=d,
            )
            db.add(record)
            await db.flush()
            await finalize_service_side_effects(db, vehicle_id, record, [])
            await queue_due_notification(db, vehicle_id, record)
            out_data = {**data, "id": record.id}
            created.append({"row": row_no, "id": record.id, "data": out_data})
            created_ids.append(record.id)
            service_ids_to_embed.append(record.id)
        else:
            log = FuelLog(
                vehicle_id=vehicle_id,
                fill_date=d,
                odometer_km=data["odometer_km"],
                litres=data["litres"],
                price_per_litre=data["price_per_litre"],
                total_cost=data["total_cost"],
                is_full_tank=data["is_full_tank"],
                notes=data["notes"],
            )
            db.add(log)
            await db.flush()
            await sync_odometer(db, vehicle, data["odometer_km"], ref_dt(d))
            await add_event(
                db,
                vehicle_id,
                "fuel",
                f"Fuel {data['litres']:.1f}L @ {data['odometer_km']:,} km",
                d,
                data["odometer_km"],
                data["total_cost"],
                log.id,
            )
            out_data = {**data, "id": log.id}
            created.append({"row": row_no, "id": log.id, "data": out_data})
            created_ids.append(log.id)

    if kind == "fuel" and created:
        await fuel_svc.recompute_efficiency(db, vehicle_id)
    await db.commit()
    for sid in service_ids_to_embed:
        queue_embedding("service", sid)

    all_rows = [
        {
            "row": r["row"],
            "id": r["id"],
            "status": "created",
            "data": r["data"],
            "errors": [],
            "duplicates": [],
        }
        for r in created
    ] + [
        {
            "row": sr["row"],
            "id": None,
            "status": "skipped",
            "data": sr["data"],
            "errors": sr["errors"],
            "duplicates": sr["duplicate_hints"],
        }
        for sr in skipped
    ]
    all_rows.sort(key=lambda r: r["row"])
    return {
        "kind": kind,
        "total_rows": len(raw_rows),
        "created": len(created),
        "skipped": len(skipped),
        "failed": len(skipped),
        "created_count": len(created),
        "skipped_count": len(skipped),
        "created_ids": created_ids,
        "created_rows": created,
        "skipped_rows": skipped,
        "rows": all_rows,
        "errors": [
            {
                "row": sr["row"],
                "message": "; ".join(sr["errors"]),
                "errors": sr["errors"],
                "duplicates": sr["duplicate_hints"],
                "duplicate_hints": sr["duplicate_hints"],
            }
            for sr in skipped
        ],
    }
