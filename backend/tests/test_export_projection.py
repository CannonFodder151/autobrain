"""Profile-export projection allowlist (AUT-1828).

A data-portability export must never leak secrets / auth / FCM / webhook /
location data. `serialize_user` projects each row through `_export_row`,
dropping the columns in `_EXPORT_DENY_COLUMNS`, and never touches tables
outside `_VEHICLE_TABLES` (auth/session/other-user tables).

Run (sqlite, no Postgres needed):
    cd backend && python3 -m pytest tests/test_export_projection.py -q
"""

import os

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:////tmp/autobrain-export-proj-test.db"
os.environ["SECRET_KEY"] = "test-secret"
os.environ["POSTGRES_USER"] = "autobrain"
os.environ["POSTGRES_PASSWORD"] = "autobrain"
os.environ["POSTGRES_DB"] = "autobrain"
os.environ["MINIO_ACCESS_KEY"] = "autobrain"
os.environ["MINIO_SECRET_KEY"] = "autobrain"
os.environ["MINIO_BUCKET"] = "autobrain-assets"
os.environ["MINIO_ENDPOINT"] = "minio:9000"
os.environ["AI_GATEWAY_API_KEY"] = "test-ai-key"
os.environ["ADMIN_API_KEY"] = "test-admin-key-0123456789-0123456789"
os.environ["MARKET_DATA_URL"] = ""
os.environ["MARKET_DATA_API_KEY"] = ""

import pytest  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine  # noqa: E402

# Self-contained sqlite engine (see test_backup_completeness.py).
engine = create_async_engine("sqlite+aiosqlite:////tmp/autobrain-export-proj-test.db")
SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

from app.db.session import Base  # noqa: E402
from app.models.logbook import LogEntry  # noqa: E402
from app.models.notification import NotificationPreference  # noqa: E402
from app.models.part import Part  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.vehicle import Vehicle  # noqa: E402
from app.services.backup import _EXPORT_DENY_COLUMNS, _export_row, serialize_user  # noqa: E402


async def _reset_schema() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)


async def _seed() -> str:
    async with SessionLocal() as db:
        user = User(
            email="owner@example.com",
            display_name="Owner",
            hashed_password="secret-hash",
            mfa_secret="mfa-secret",
            role="user",
            stripe_customer_id="cus_leak",
        )
        db.add(user)
        await db.flush()
        vehicle = Vehicle(user_id=user.id, nickname="Shared whip")
        db.add(vehicle)
        await db.flush()
        db.add(
            NotificationPreference(
                user_id=user.id,
                vehicle_id=vehicle.id,
                discord_webhook_url="https://discord.com/api/webhooks/leak",
                fcm_token="fcm-leak-token",
            )
        )
        db.add(
            LogEntry(
                vehicle_id=vehicle.id,
                started_at=__import__("datetime").datetime(2026, 1, 2, tzinfo=__import__("datetime").timezone.utc),
                start_location="123 Secret St",
                start_lat=1.1,
                start_lng=2.2,
                end_location="456 Hidden Ave",
                gps_samples=[{"t": 1, "lat": 1.1, "lon": 2.2}],
            )
        )
        db.add(
            Part(
                vehicle_id=vehicle.id,
                name="Brake pad",
                location="garage shelf B",
            )
        )
        await db.commit()
        return user.id


@pytest.mark.asyncio
async def test_export_drops_sensitive_columns() -> None:
    await _reset_schema()
    user_id = await _seed()
    async with SessionLocal() as db:
        data = await serialize_user(db, user_id)
    rows = data["data"]

    # users: secrets/auth stripped, safe fields kept.
    urow = rows["users"][0]
    assert urow["email"] == "owner@example.com"
    assert urow["display_name"] == "Owner"
    for secret in (
        "hashed_password", "mfa_secret", "mfa_enabled", "token_version", "role",
        "stripe_customer_id", "stripe_subscription_id", "stripe_subscription_status",
        "stripe_price_id", "has_had_trial", "iap_platform", "iap_product_id",
        "iap_transaction_id", "iap_original_transaction_id", "iap_purchase_token",
        "iap_expires_at", "iap_status", "iap_refreshed_at",
    ):
        assert secret not in urow, f"users.{secret} leaked into export"

    # notification_preferences: FCM/webhook stripped.
    npref = rows["notification_preferences"][0]
    assert "discord_webhook_url" not in npref
    assert "fcm_token" not in npref

    # logbook_entries: location stripped.
    log = rows["logbook_entries"][0]
    for loc in ("start_location", "end_location", "start_lat", "start_lng",
                "end_lat", "end_lng", "gps_samples", "device_id", "device_trip_id"):
        assert loc not in log, f"logbook_entries.{loc} leaked into export"

    # parts: location stripped.
    part = rows["parts"][0]
    assert part["name"] == "Brake pad"
    assert "location" not in part


def test_deny_list_covers_declared_categories() -> None:
    """Pure unit check: the deny list names secrets/FCM/webhook/auth/location."""
    assert "hashed_password" in _EXPORT_DENY_COLUMNS["users"]
    assert "fcm_token" in _EXPORT_DENY_COLUMNS["notification_preferences"]
    assert "discord_webhook_url" in _EXPORT_DENY_COLUMNS["notification_preferences"]
    assert "start_location" in _EXPORT_DENY_COLUMNS["logbook_entries"]
    assert "location" in _EXPORT_DENY_COLUMNS["parts"]


def test_export_row_drops_denied_columns() -> None:
    """Pure unit test of `_export_row` projection on a fake table/row."""
    from sqlalchemy import Table, Column, String, MetaData

    meta = MetaData()
    fake = Table(
        "users", meta,
        Column("id", String, primary_key=True),
        Column("email", String),
        Column("hashed_password", String),
        Column("mfa_secret", String),
    )
    row = {"id": "1", "email": "a@b.c", "hashed_password": "h", "mfa_secret": "m"}
    out = _export_row(fake, row)
    assert out == {"id": "1", "email": "a@b.c"}
    # A table not in the deny list passes every column through.
    other = Table("vehicles", meta, Column("id", String, primary_key=True), Column("nickname", String))
    assert _export_row(other, {"id": "2", "nickname": "v"}) == {"id": "2", "nickname": "v"}
