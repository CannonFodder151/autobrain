"""Household export bundle (AUT-404 AC6).

Owner-only ZIP with an explicit projection allowlist. Never raw
``serialize_user``: secrets / FCM / webhook / auth / location / other users'
data are excluded. Viewer gets 403; enforced in the router.
"""

import csv
import io
import zipfile
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.db.session import Base
from app.models.household import Household, HouseholdMember, HouseholdVehicle
from app.models.user import User
from app.models.vehicle import Vehicle

logger = get_logger(__name__)

# Tables never included in a household export (contain secrets / other users /
# attachments / location-rich data the viewer must not receive).
_EXCLUDED_TABLES = {
    "notification_preferences",   # fcm_token, discord_webhook_url
    "notification_deliveries",
    "receipts",                   # attachments / keys
    "parts",
    "valuation_snapshots",
    "extracted_items",
    "part_movements",
}

# Logbook location/polyline/photo-key fields redacted for viewers (A5).
_LOGBOOK_REDACT = {
    "start_location", "end_location", "start_lat", "start_lng",
    "end_lat", "end_lng", "gps_samples", "start_photo_key", "end_photo_key",
}

# Columns never emitted for a vehicle row.
_VEHICLE_DROP = {"embedding"}

# Safe user projection: id + display_name only.
_USER_SAFE = {"id", "display_name"}


def _jsonable(value):
    if isinstance(value, (datetime,)):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if hasattr(value, "isoformat"):
        try:
            return value.isoformat()
        except TypeError:
            return str(value)
    return value


def _row_dict(row) -> dict:
    return {key: _jsonable(getattr(row, key)) for key in row.__dict__ if not key.startswith("_")}


async def _vehicle_rows(db: AsyncSession, vehicle_ids: list[str]) -> dict:
    """Projection for the allowlisted vehicle-scoped tables."""
    out: dict[str, list[dict]] = {}
    tables = Base.metadata.tables
    for name in (
        "fuel_logs", "service_records", "service_items", "modifications",
        "vehicle_events", "logbook_entries", "diagnostics", "obd_codes",
    ):
        table = tables.get(name)
        if table is None:
            continue
        stmt = select(table).where(table.c.vehicle_id.in_(vehicle_ids))
        rows = (await db.execute(stmt)).mappings().all()
        data = []
        for row in rows:
            d = {k: _jsonable(v) for k, v in row.items()}
            if name == "logbook_entries":
                for key in _LOGBOOK_REDACT:
                    d.pop(key, None)
            data.append(d)
        out[name] = data
    return out


async def build_household_export(
    db: AsyncSession, owner_id: str, household_id: str
) -> bytes:
    """Build the privacy-safe household export ZIP bytes (owner only)."""
    household = await db.get(Household, household_id)
    if not household or household.owner_user_id != owner_id:
        raise PermissionError("Not the household owner")

    links = list((await db.execute(
        select(HouseholdVehicle.vehicle_id).where(HouseholdVehicle.household_id == household_id)
    )).scalars().all())
    vehicle_ids = list(links)
    vehicles = {}
    for vid in vehicle_ids:
        v = await db.get(Vehicle, vid)
        if v and v.user_id == owner_id:
            vehicles[vid] = v

    # Members visible to owner: user_id, display_name, role, status (no email).
    members = list((await db.execute(
        select(HouseholdMember).where(HouseholdMember.household_id == household_id)
    )).scalars().all())
    member_proj = [
        {"user_id": m.user_id, "role": m.role, "status": m.status}
        for m in members
    ]
    member_users = await db.execute(
        select(User.id, User.display_name).where(User.id.in_([m.user_id for m in members]))
    ) if members else []
    display = {uid: name for uid, name in member_users} if members else {}
    for mp in member_proj:
        mp["display_name"] = display.get(mp["user_id"], "")

    household_proj = {
        "id": household.id,
        "name": household.name,
        "owner_user_id": household.owner_user_id,
        "members": member_proj,
        "vehicles": [
            {"vehicle_id": vid, "nickname": vehicles[vid].nickname if vid in vehicles else vid}
            for vid in vehicle_ids
        ],
    }

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("household.json", _dump_json(household_proj))

        # Per-vehicle JSON (explicit projection, embedding dropped).
        for vid in vehicle_ids:
            v = vehicles.get(vid)
            if not v:
                continue
            vehicle_proj = {
                k: _jsonable(getattr(v, k))
                for k in v.__dict__
                if not k.startswith("_") and k not in _VEHICLE_DROP
            }
            zf.writestr(f"vehicles/{vid}.json", _dump_json(vehicle_proj))

        # Allowlisted vehicle-scoped tables (scoped to household vehicles).
        table_data = await _vehicle_rows(db, vehicle_ids)
        for name, rows in table_data.items():
            zf.writestr(f"{name}.json", _dump_json(rows))

        # Safe users projection (household members only): id + display_name.
        safe_users = [
            {"id": uid, "display_name": display.get(uid, "")}
            for uid in ([m.user_id for m in members])
        ]
        zf.writestr("users.json", _dump_json(safe_users))

        # Costs CSV: per-vehicle fuel/service/mod/tco + grand totals.
        csv_buf = io.StringIO()
        writer = csv.writer(csv_buf)
        writer.writerow(["vehicle_id", "nickname", "fuel", "service", "mods", "tco"])
        grand = {"fuel": 0.0, "service": 0.0, "mod": 0.0, "tco": 0.0}
        # Reuse analytics raw totals.
        from app.services.analytics import compute_vehicle_analytics
        for vid in vehicle_ids:
            data = await compute_vehicle_analytics(db, vid)
            row = {
                "fuel": round(data["fuel_total"], 2),
                "service": round(data["service_total"], 2),
                "mod": round(data["mod_total"], 2),
                "tco": round(data["tco"], 2),
            }
            for k in grand:
                grand[k] += row[k]
            nickname = vehicles[vid].nickname if vid in vehicles else vid
            writer.writerow([vid, nickname, row["fuel"], row["service"], row["mod"], row["tco"]])
        writer.writerow([])
        writer.writerow(["TOTAL", "", round(grand["fuel"], 2), round(grand["service"], 2),
                         round(grand["mod"], 2), round(grand["tco"], 2)])
        zf.writestr("costs.csv", csv_buf.getvalue())

    return buf.getvalue()


def _dump_json(obj) -> str:
    import json
    return json.dumps(obj, default=_jsonable, allow_nan=False)
