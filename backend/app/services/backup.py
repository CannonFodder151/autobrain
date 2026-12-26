"""Full-database backup/restore (admin only).

Serialises every table to a portable JSON snapshot — used by the admin
backup/restore endpoints, the scheduled daily backup, and server migration.
Restoring wipes existing data (admin-only operation) then re-inserts the
snapshot with original IDs, so foreign keys and relationships are preserved.
"""

import asyncio
import hashlib
import hmac
import json
import math
import os
import tempfile
from datetime import date, datetime, timezone

import sqlalchemy
from sqlalchemy import delete, select
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.db.session import Base
from app.models.household import Household, HouseholdMember, HouseholdVehicle
from app.models.vehicle import Vehicle

logger = get_logger(__name__)

# Table order is derived from SQLAlchemy's FK-aware `metadata.sorted_tables`
# (parent-first for insertion, reversed for deletion) instead of a hardcoded
# list. A hand-maintained list drifts — it previously missed
# `market_listing_cache`, `revoked_refresh_tokens`, and (until 2026-08-10)
# `vehicle_shares`, so full backups silently dropped those tables and a restore
# of such a snapshot wiped the corresponding rows (AUT-521).
_TABLES = {name: table for name, table in Base.metadata.tables.items()}

_SERIALIZE_ATTEMPTS = 3
_SERIALIZE_BACKOFF = 0.2


def _backup_order() -> list[str]:
    return [t.name for t in Base.metadata.sorted_tables]


def _jsonable(value):
    # Non-finite floats (NaN/inf) come back from Postgres FLOAT columns when a
    # computation produced a degenerate value (0/0, x/0, an empty range). The
    # default json emitter writes the non-standard ``NaN``/``Infinity`` tokens
    # (forbidden by RFC 8259); strict backup agents reject the snapshot and
    # report a failed job (AUT-1854). Coerce them to null so the backup is
    # always strict-JSON regardless of real-world data.
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, (datetime,)):
        return value.isoformat()
    if hasattr(value, "isoformat"):
        try:
            return value.isoformat()
        except TypeError:
            return str(value)
    return value


async def serialize_all(db: AsyncSession) -> dict:
    """Serialize every table into a JSON-ready dict.

    Retries on transient DB errors (broken/closed connection mid-deploy, DB
    restart) so the hourly backup doesn't alert on a blip (AUT-696).
    """
    for attempt in range(_SERIALIZE_ATTEMPTS):
        try:
            return await _serialize_once(db)
        except (OperationalError, InterfaceError) as exc:
            if attempt == _SERIALIZE_ATTEMPTS - 1:
                raise
            logger.warning("backup_serialize_transient_retry", attempt=attempt + 1, error=str(exc))
            await db.rollback()
            await asyncio.sleep(_SERIALIZE_BACKOFF * (attempt + 1))
    raise RuntimeError("unreachable")  # pragma: no cover


async def _serialize_once(db: AsyncSession) -> dict:
    data: dict[str, list[dict]] = {}
    for name in _backup_order():
        table = _TABLES.get(name)
        if table is None:
            continue
        rows = (await db.execute(select(table))).mappings().all()
        data[name] = [
            {key: _jsonable(row[key]) for key in row.keys()} for row in rows
        ]
    return {
        "app": "autobrain",
        "kind": "backup",
        "version": 1,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "data": data,
    }


def dump_backup(data: dict) -> bytes:
    """Serialize a backup dict to JSON bytes, appending an integrity checksum."""
    payload = {k: v for k, v in data.items() if k != "checksum"}
    payload["checksum"] = _compute_checksum(payload)
    # allow_nan=False ensures a genuine ValueError rather than silently emitting
    # the non-standard NaN/Infinity tokens (RFC 8259) — backups must stay strict
    # JSON so off-box agents can parse them (AUT-1854).
    return json.dumps(payload, indent=2, allow_nan=False).encode("utf-8")


# Expected schema version for backup files
BACKUP_SCHEMA_VERSION = 1


def _compute_checksum(data: dict) -> str:
    """Compute SHA-256 checksum of the backup data (excluding the checksum field)."""
    # Create a copy without the checksum field for verification
    verify_data = {k: v for k, v in data.items() if k != "checksum"}
    serialized = json.dumps(
        verify_data, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    return hashlib.sha256(serialized).hexdigest()


def _validate_backup_schema(data: dict) -> None:
    """Validate backup file schema and checksum."""
    if not isinstance(data, dict):
        raise ValueError("Backup must be a JSON object")
    if data.get("app") != "autobrain":
        raise ValueError("Not an AutoBrain backup file (invalid app)")
    if data.get("kind") != "backup":
        raise ValueError("Not an AutoBrain backup file (invalid kind)")
    if data.get("version") != BACKUP_SCHEMA_VERSION:
        raise ValueError(f"Unsupported backup schema version: {data.get('version')} (expected {BACKUP_SCHEMA_VERSION})")
    if "data" not in data or not isinstance(data["data"], dict):
        raise ValueError("Backup file has no data object")
    if "checksum" not in data:
        raise ValueError("Backup file missing checksum")
    
    # Verify checksum
    expected_checksum = _compute_checksum(data)
    if not hmac.compare_digest(data["checksum"], expected_checksum):
        raise ValueError("Backup file checksum mismatch — file may be corrupted or tampered")


def load_backup(raw: bytes) -> dict:
    data = json.loads(raw.decode("utf-8"))
    _validate_backup_schema(data)
    return data


async def restore_all(db: AsyncSession, data: dict) -> None:
    """Wipe the database and re-insert the snapshot. Admin-only operation.

    Runs in a single transaction so a failure mid-restore leaves the DB unchanged.
    """
    if not isinstance(data.get("data"), dict):
        raise ValueError("Backup file has no data")

    async with db.begin():
        # Delete children-first.
        for name in reversed(_backup_order()):
            table = _TABLES.get(name)
            if table is not None:
                await db.execute(delete(table))
        await db.flush()

        for name in _backup_order():
            table = _TABLES.get(name)
            if table is None:
                continue
            for row in data["data"].get(name, []):
                await db.execute(table.insert().values(**_coerce_values(table, row)))
    logger.info("restore_completed", tables=len(_backup_order()))


# --- user-scoped profile export (data portability) ---
# vehicle-scoped tables: (table, vehicle_col). Tables without a direct vehicle
# column are reached through a parent id via _via.
_VEHICLE_TABLES = [
    "vehicles", "vehicle_events", "service_records", "fuel_logs",
    "diagnostics", "modifications", "parts", "receipts",
    "valuation_snapshots", "notification_preferences", "logbook_entries", "obd_codes",
]

# Profile-export projection: columns stripped from a data-portability dump
# because they are secrets, auth material, push/webhook endpoints, or location
# data that must not leave the server (AUT-1828 export projection). Tables not
# in _VEHICLE_TABLES (auth/session/other-user tables such as
# revoked_refresh_tokens, vehicle_shares) are never part of a profile export.
_EXPORT_DENY_COLUMNS: dict[str, set[str]] = {
    "users": {
        "hashed_password", "mfa_secret", "mfa_enabled", "token_version",
        "role", "social_banned", "pending",
        "stripe_customer_id", "stripe_subscription_id", "stripe_subscription_status", "stripe_price_id",
        "has_had_trial",
        "iap_platform", "iap_product_id", "iap_transaction_id", "iap_original_transaction_id",
        "iap_purchase_token", "iap_expires_at", "iap_status", "iap_refreshed_at",
    },
    "notification_preferences": {"discord_webhook_url", "fcm_token"},
    "logbook_entries": {
        "start_location", "end_location", "start_lat", "start_lng",
        "end_lat", "end_lng", "gps_samples", "device_id", "device_trip_id",
    },
    "parts": {"location"},
}


def _export_row(table, row: dict) -> dict:
    """Return a row dict with projection-denied columns dropped.

    The deny list is applied per-table so a profile export never leaks
    secrets/FCM/webhook/auth/location data regardless of what the ORM returns.
    """
    denied = _EXPORT_DENY_COLUMNS.get(table.name, set())
    return {
        key: _jsonable(row[key])
        for key in row.keys()
        if key not in denied
    }


async def serialize_user(db: AsyncSession, user_id: str) -> dict:
    """Serialize one user + all their vehicles and data (profile export)."""
    vehicles = list((await db.execute(
        select(_TABLES["vehicles"]).where(_TABLES["vehicles"].c.user_id == user_id)
    )).mappings().all())
    vehicle_ids = {v["id"] for v in vehicles}
    data: dict[str, list[dict]] = {}
    data["users"] = [
        _export_row(_TABLES["users"], r)
        for r in (await db.execute(
            select(_TABLES["users"]).where(_TABLES["users"].c.id == user_id)
        )).mappings().all()
    ]
    for name in _VEHICLE_TABLES:
        table = _TABLES.get(name)
        if table is None:
            continue
        if name == "vehicles":
            # Already fetched above, scoped to this user (the vehicles table has
            # user_id, not vehicle_id).
            data[name] = [_export_row(table, r) for r in vehicles]
            continue
        stmt = select(table)
        if "vehicle_id" in table.c:
            stmt = stmt.where(table.c.vehicle_id.in_(vehicle_ids))
        elif "user_id" in table.c:
            stmt = stmt.where(table.c.user_id == user_id)
        rows = (await db.execute(stmt)).mappings().all()
        data[name] = [_export_row(table, r) for r in rows]

    # Children without a direct vehicle_id: service_items, part_movements, extracted_items.
    si = _TABLES["service_records"]
    rows = (await db.execute(
        select(_TABLES["service_items"]).where(
            _TABLES["service_items"].c.service_id.in_(
                select(si.c.id).where(si.c.vehicle_id.in_(vehicle_ids))
            )
        )
    )).mappings().all()
    data["service_items"] = [_export_row(_TABLES["service_items"], r) for r in rows]

    pm = _TABLES["parts"]
    rows = (await db.execute(
        select(_TABLES["part_movements"]).where(
            _TABLES["part_movements"].c.part_id.in_(
                select(pm.c.id).where(pm.c.vehicle_id.in_(vehicle_ids))
            )
        )
    )).mappings().all()
    data["part_movements"] = [_export_row(_TABLES["part_movements"], r) for r in rows]

    rc = _TABLES["receipts"]
    rows = (await db.execute(
        select(_TABLES["extracted_items"]).where(
            _TABLES["extracted_items"].c.receipt_id.in_(
                select(rc.c.id).where(rc.c.vehicle_id.in_(vehicle_ids))
            )
        )
    )).mappings().all()
    data["extracted_items"] = [_export_row(_TABLES["extracted_items"], r) for r in rows]

    return {
        "app": "autobrain",
        "kind": "profile",
        "version": 1,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "data": data,
    }


async def serialize_household_export(db: AsyncSession, household_id: str) -> dict:
    """Privacy-safe household export with an explicit projection (AUT-404 AC6).

    Never raw-serializes users/vehicles. Excludes notification preferences /
    deliveries, receipts, parts, valuation snapshots, and strips logbook
    location fields. Viewer-safe: no emails, no auth fields, no secrets.
    """
    household = await db.get(Household, household_id)
    if not household:
        raise ValueError("Household not found")

    members = list(
        (await db.scalars(
            select(HouseholdMember).where(HouseholdMember.household_id == household_id).order_by(HouseholdMember.created_at.asc())
        )).all()
    )
    links = list(
        (await db.scalars(
            select(HouseholdVehicle).where(HouseholdVehicle.household_id == household_id).order_by(HouseholdVehicle.vehicle_id.asc())
        )).all()
    )

    vehicle_ids = [l.vehicle_id for l in links]
    vehicles = list(
        (await db.scalars(select(Vehicle).where(Vehicle.id.in_(vehicle_ids)).order_by(Vehicle.nickname.asc()))).all()
    ) if vehicle_ids else []

    _VEHICLE_SAFE_FIELDS = (
        "id", "nickname", "rego", "rego_state", "vin", "make", "model", "year",
        "colour", "body_type", "engine", "transmission", "odometer_km", "condition",
        "vehicle_type", "fuel_type", "powertrain", "club_reg", "is_primary",
        "rego_status", "rego_expiry_date", "rego_checked_at", "created_at",
    )

    vehicles_out = []
    for v in vehicles:
        row = {}
        for f in _VEHICLE_SAFE_FIELDS:
            value = getattr(v, f, None)
            if isinstance(value, (datetime, date)):
                value = value.isoformat()
            row[f] = value
        vehicles_out.append(row)

    from app.services.analytics import compute_vehicle_analytics
    costs = []
    for v in vehicles:
        data = await compute_vehicle_analytics(db, v.id)
        s = data["summary"]
        costs.append({
            "vehicle_id": v.id,
            "nickname": v.nickname,
            "fuel": s["fuel_total"],
            "service": s["service_total"],
            "mods": s["mod_total"],
            "tco": s["total_cost_of_ownership"],
        })

    return {
        "app": "autobrain",
        "kind": "household_export",
        "version": 1,
        "household": {
            "id": household.id,
            "name": household.name,
            "owner_user_id": household.owner_user_id,
            "created_at": household.created_at.isoformat() if isinstance(household.created_at, datetime) else household.created_at,
        },
        "members": [
            {"user_id": m.user_id, "display_name": m.display_name, "role": m.role, "status": m.status}
            for m in members
        ],
        "vehicles": vehicles_out,
        "costs": costs,
    }


def _coerce_values(table, row: dict) -> dict:
    """Rehydrate serialized values for a table insert.

    `_jsonable` stringifies datetimes/date, so on restore we parse them back to
    native types per the column definition before inserting.
    """
    from datetime import date, datetime

    values = {}
    for key, value in row.items():
        if value is None or key not in table.c:
            values[key] = value
            continue
        col_type = table.c[key].type
        if isinstance(col_type, (sqlalchemy.DateTime,)) and isinstance(value, str):
            values[key] = datetime.fromisoformat(value)
        elif isinstance(col_type, (sqlalchemy.Date,)) and isinstance(value, str):
            values[key] = date.fromisoformat(value[:10])
        else:
            values[key] = value
    return values


async def delete_user_complete(db: AsyncSession, user_id: str) -> None:
    """Delete a user and every row referencing them (vehicles, prefs, deliveries).

    The schema has no ON DELETE CASCADE, so user deletion must remove child
    rows explicitly or it fails with a foreign-key violation.
    """
    await cleanup_user_households(db, user_id)
    await _delete_user_data(db, user_id)
    await db.execute(
        _TABLES["vehicle_shares"].delete().where(
            _TABLES["vehicle_shares"].c.invitee_user_id == user_id
        )
    )
    await db.execute(
        _TABLES["notification_preferences"].delete().where(
            _TABLES["notification_preferences"].c.user_id == user_id
        )
    )
    vehicle_ids = list((await db.execute(
        select(_TABLES["vehicles"].c.id).where(_TABLES["vehicles"].c.user_id == user_id)
    )).scalars().all())
    if vehicle_ids:
        await db.execute(
            _TABLES["notification_deliveries"].delete().where(
                _TABLES["notification_deliveries"].c.vehicle_id.in_(vehicle_ids)
            )
        )
    await db.flush()
    await db.execute(_TABLES["users"].delete().where(_TABLES["users"].c.id == user_id))
    await db.commit()


async def unlink_vehicle_from_households(db: AsyncSession, vehicle_id: str) -> None:
    """Remove one vehicle's household link, purge member prefs for it, and drop
    any household left empty (no vehicles) so invites aren't orphaned (AUT-404
    A10)."""
    from app.models.household import Household, HouseholdMember, HouseholdVehicle
    from app.models.notification import NotificationPreference
    from sqlalchemy import select

    hh_rows = list(
        (
            await db.execute(
                select(HouseholdVehicle.household_id).where(
                    HouseholdVehicle.vehicle_id == vehicle_id
                )
            )
        ).all()
    )
    hh_ids = [r[0] for r in hh_rows]
    if hh_ids:
        await db.execute(
            delete(NotificationPreference).where(
                NotificationPreference.vehicle_id == vehicle_id
            )
        )
        await db.execute(
            delete(HouseholdVehicle).where(HouseholdVehicle.vehicle_id == vehicle_id)
        )
        for hh_id in hh_ids:
            remaining = await db.scalar(
                select(HouseholdVehicle).where(HouseholdVehicle.household_id == hh_id)
            )
            if remaining is None:
                await db.execute(
                    delete(HouseholdMember).where(
                        HouseholdMember.household_id == hh_id
                    )
                )
                await db.execute(
                    delete(Household).where(Household.id == hh_id)
                )
    await db.flush()


async def cleanup_user_households(db: AsyncSession, user_id: str) -> None:
    """Remove a user's household memberships and any household they own.

    Called on account deletion (AUT-404 A10). The schema has no cascade, so
    links/members/owned households are removed explicitly.
    """
    from app.models.household import Household, HouseholdMember, HouseholdVehicle
    from sqlalchemy import delete, select

    await db.execute(
        delete(HouseholdMember).where(HouseholdMember.user_id == user_id)
    )
    owned = list(
        (
            await db.scalars(
                select(Household).where(Household.owner_user_id == user_id)
            )
        ).all()
    )
    for hh in owned:
        await db.execute(
            delete(HouseholdVehicle).where(HouseholdVehicle.household_id == hh.id)
        )
        await db.execute(
            delete(HouseholdMember).where(HouseholdMember.household_id == hh.id)
        )
        await db.execute(delete(Household).where(Household.id == hh.id))
    await db.flush()


async def _insert_profile_rows(db: AsyncSession, raw: dict, user_id: str) -> None:
    """Insert a profile's vehicles + child rows (from a serialized profile)."""
    for name in _VEHICLE_TABLES:
        table = _TABLES.get(name)
        if table is None:
            continue
        for row in raw.get(name, []):
            if name == "vehicles" and row.get("user_id") != user_id:
                continue
            # Skip tables owned purely by a user (not vehicle-scoped); those are
            # not part of a vehicle profile. Vehicles is handled above.
            if "user_id" in table.c and "vehicle_id" not in table.c and name != "vehicles":
                continue
            await db.execute(table.insert().values(**_coerce_values(table, row)))
    for name in ("service_items", "part_movements", "extracted_items"):
        for row in raw.get(name, []):
            await db.execute(_TABLES[name].insert().values(**_coerce_values(_TABLES[name], row)))


async def _delete_user_data(db: AsyncSession, user_id: str) -> None:
    """Delete all of a user's vehicles + child records (not the user row)."""
    vehicle_ids = list((await db.execute(
        select(_TABLES["vehicles"].c.id).where(_TABLES["vehicles"].c.user_id == user_id)
    )).scalars().all())

    # Community Garage (AUT-332): remove the user's social footprint first.
    build_ids = []
    if vehicle_ids:
        build_ids = list((await db.execute(
            select(_TABLES["social_builds"].c.id).where(
                _TABLES["social_builds"].c.vehicle_id.in_(vehicle_ids)
            )
        )).scalars().all())
    if build_ids:
        await db.execute(
            _TABLES["social_build_flags"].delete().where(
                _TABLES["social_build_flags"].c.build_id.in_(build_ids)
            )
        )
        await db.execute(
            _TABLES["social_share_scopes"].delete().where(
                _TABLES["social_share_scopes"].c.build_id.in_(build_ids)
            )
        )
        await db.execute(
            _TABLES["social_photos"].delete().where(
                _TABLES["social_photos"].c.build_id.in_(build_ids)
            )
        )
        await db.execute(
            _TABLES["social_comments"].delete().where(
                _TABLES["social_comments"].c.build_id.in_(build_ids)
            )
        )
        await db.execute(
            _TABLES["social_likes"].delete().where(
                _TABLES["social_likes"].c.build_id.in_(build_ids)
            )
        )
    # The user's own photos/comments/likes on other people's builds.
    if "social_photos" in _TABLES:
        await db.execute(
            _TABLES["social_photos"].delete().where(
                _TABLES["social_photos"].c.uploader_user_id == user_id
            )
        )
    if build_ids:
        await db.execute(
            _TABLES["social_builds"].delete().where(
                _TABLES["social_builds"].c.id.in_(build_ids)
            )
        )
    # The user's own build reports on other people's posts (AUT-905): the
    # flagged_by_user_id FK would otherwise strand rows and fail the user delete.
    if "social_build_flags" in _TABLES:
        await db.execute(
            _TABLES["social_build_flags"].delete().where(
                _TABLES["social_build_flags"].c.flagged_by_user_id == user_id
            )
        )
    if "social_comments" in _TABLES:
        await db.execute(
            _TABLES["social_comments"].delete().where(
                _TABLES["social_comments"].c.author_user_id == user_id
            )
        )
    if "social_likes" in _TABLES:
        await db.execute(
            _TABLES["social_likes"].delete().where(
                _TABLES["social_likes"].c.author_user_id == user_id
            )
        )

    if not vehicle_ids:
        await db.flush()
        return
    await db.execute(
        _TABLES["vehicle_shares"].delete().where(
            _TABLES["vehicle_shares"].c.vehicle_id.in_(vehicle_ids)
        )
    )
    # Children first (reverse dependency order).
    for name in ("service_items", "obd_codes", "logbook_entries", "notification_preferences",
                 "valuation_snapshots", "extracted_items", "part_movements", "receipts",
                 "diagnostics", "modifications", "parts", "fuel_logs", "service_records",
                 "vehicle_events", "vehicles"):
        table = _TABLES.get(name)
        if table is None:
            continue
        if name == "part_movements":
            stmt = table.delete().where(
                table.c.part_id.in_(
                    select(_TABLES["parts"].c.id).where(_TABLES["parts"].c.vehicle_id.in_(vehicle_ids))
                )
            )
        elif name == "extracted_items":
            stmt = table.delete().where(
                table.c.receipt_id.in_(
                    select(_TABLES["receipts"].c.id).where(_TABLES["receipts"].c.vehicle_id.in_(vehicle_ids))
                )
            )
        elif name == "service_items":
            stmt = table.delete().where(
                table.c.service_id.in_(
                    select(_TABLES["service_records"].c.id).where(_TABLES["service_records"].c.vehicle_id.in_(vehicle_ids))
                )
            )
        else:
            # Vehicles table is owned by user_id; every other vehicle-scoped
            # table in the delete list has a vehicle_id column.
            if name == "vehicles":
                stmt = table.delete().where(table.c.user_id == user_id)
            else:
                stmt = table.delete().where(table.c.vehicle_id.in_(vehicle_ids))
        await db.execute(stmt)
    await db.flush()


async def restore_user_data(db: AsyncSession, user_id: str, data: dict) -> None:
    """Restore/override a user's profile data.

    Wipes the target user's existing vehicles + records and replaces them with
    the profile's data (original IDs preserved). User identity (email/password)
    stays the target account; user-level settings are updated from the profile.
    """
    raw = data.get("data") or {}
    users = raw.get("users") or []
    if not users:
        raise ValueError("Profile export contains no user")

    await _delete_user_data(db, user_id)
    await db.flush()

    # Apply user-level settings from the profile (not email/password/role).
    profile_user = users[0]
    allowed_user_fields = (
        "display_name", "max_vehicles", "free_account", "obd_enabled", "obd_auto_connect",
    )
    updates = {k: v for k, v in profile_user.items() if k in allowed_user_fields}
    if updates:
        await db.execute(
            _TABLES["users"].update().where(_TABLES["users"].c.id == user_id).values(**updates)
        )

    await _insert_profile_rows(db, raw, user_id)
    await db.commit()


async def import_user(db: AsyncSession, data: dict) -> str:
    """Import a profile export into the current instance.

    Returns the imported user id. If the user already exists (by email) the
    import is rejected; a new user is created from the profile.
    """
    raw = data.get("data") or {}
    users = raw.get("users") or []
    if not users:
        raise ValueError("Profile export contains no user")
    user_row = users[0]
    email = user_row.get("email")
    if not email:
        raise ValueError("Profile export has no email")

    existing = await db.scalar(select(_TABLES["users"].c.id).where(_TABLES["users"].c.email == email))
    if existing:
        raise ValueError(f"An account for {email} already exists on this server")

    user_id = user_row["id"]
    await db.execute(_TABLES["users"].insert().values(**user_row))
    await db.flush()

    await _insert_profile_rows(db, raw, user_id)
    await db.commit()
    return user_id
