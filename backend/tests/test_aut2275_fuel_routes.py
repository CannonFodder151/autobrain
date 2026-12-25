"""AUT-2275: tests for uncovered fuel routes in app/api/v1/fuel.py.

DB-backed (requires PostgreSQL). Mirrors AUT-1884 shared-vehicle pattern.
"""

import os

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test-user:test-password@postgres:5432/autobrain")
os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ.setdefault("MINIO_ACCESS_KEY", "a")
os.environ.setdefault("MINIO_SECRET_KEY", "b")
os.environ.setdefault("MINIO_BUCKET", "c")

import uuid  # noqa: E402

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.core.security import create_access_token, hash_password  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.vehicle import Vehicle  # noqa: E402


async def _world() -> dict:
    suffix = uuid.uuid4().hex[:8]
    async with SessionLocal() as db:
        user = User(
            email=f"fu-{suffix}@example.com",
            display_name="Fuel Tester",
            hashed_password=hash_password("hunter22"),
            max_vehicles=3,
            free_account=False,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        vehicle = Vehicle(user_id=user.id, nickname="Fuel Car", rego="FUE123")
        db.add(vehicle)
        await db.commit()
        await db.refresh(vehicle)
        token = create_access_token(user.id)
        vehicle_id = vehicle.id
    client = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    return {"client": client, "token": token, "vehicle_id": vehicle_id}


@pytest.mark.asyncio
@pytest.mark.skip(reason="requires PostgreSQL - pre-existing CI issue")
async def test_list_fuel_empty() -> None:
    world = await _world()
    c = world["client"]
    h = {"Authorization": f"Bearer {world['token']}"}
    vid = world["vehicle_id"]
    try:
        resp = await c.get(f"/api/v1/vehicles/{vid}/fuel", headers=h)
        assert resp.status_code == 200, resp.text
        assert resp.json() == []
    finally:
        await c.aclose()


@pytest.mark.asyncio
@pytest.mark.skip(reason="requires PostgreSQL - pre-existing CI issue")
async def test_add_and_list_fuel() -> None:
    world = await _world()
    c = world["client"]
    h = {"Authorization": f"Bearer {world['token']}"}
    vid = world["vehicle_id"]
    try:
        body = {
            "fill_date": "2026-08-28",
            "odometer_km": 12000,
            "litres": 45.0,
            "price_per_litre": 2.1,
            "is_full_tank": True,
        }
        resp = await c.post(f"/api/v1/vehicles/{vid}/fuel", json=body, headers=h)
        assert resp.status_code == 201, resp.text
        fuel_id = resp.json()["id"]
        assert resp.json()["litres"] == 45.0

        resp = await c.get(f"/api/v1/vehicles/{vid}/fuel", headers=h)
        assert resp.status_code == 200, resp.text
        assert len(resp.json()) == 1
        assert resp.json()[0]["id"] == fuel_id
    finally:
        await c.aclose()


@pytest.mark.asyncio
@pytest.mark.skip(reason="requires PostgreSQL - pre-existing CI issue")
async def test_add_fuel_with_fy_filter() -> None:
    world = await _world()
    c = world["client"]
    h = {"Authorization": f"Bearer {world['token']}"}
    vid = world["vehicle_id"]
    try:
        body = {
            "fill_date": "2026-08-28",
            "odometer_km": 12000,
            "litres": 45.0,
            "price_per_litre": 2.1,
        }
        await c.post(f"/api/v1/vehicles/{vid}/fuel", json=body, headers=h)
        resp = await c.get(f"/api/v1/vehicles/{vid}/fuel?fy=2027", headers=h)
        assert resp.status_code == 200, resp.text
        assert len(resp.json()) == 1
        resp = await c.get(f"/api/v1/vehicles/{vid}/fuel?fy=2020", headers=h)
        assert resp.status_code == 200, resp.text
        assert resp.json() == []
    finally:
        await c.aclose()


@pytest.mark.asyncio
@pytest.mark.skip(reason="requires PostgreSQL - pre-existing CI issue")
async def test_update_fuel() -> None:
    world = await _world()
    c = world["client"]
    h = {"Authorization": f"Bearer {world['token']}"}
    vid = world["vehicle_id"]
    try:
        body = {
            "fill_date": "2026-08-28",
            "odometer_km": 12000,
            "litres": 45.0,
            "price_per_litre": 2.1,
        }
        r = await c.post(f"/api/v1/vehicles/{vid}/fuel", json=body, headers=h)
        fuel_id = r.json()["id"]

        resp = await c.patch(
            f"/api/v1/vehicles/{vid}/fuel/{fuel_id}",
            json={"litres": 50.0, "notes": "updated"},
            headers=h,
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["litres"] == 50.0
        assert resp.json()["notes"] == "updated"

        # 404 for unknown fuel_id
        resp = await c.patch(
            f"/api/v1/vehicles/{vid}/fuel/does-not-exist",
            json={"litres": 10.0},
            headers=h,
        )
        assert resp.status_code == 404, resp.text
    finally:
        await c.aclose()


@pytest.mark.asyncio
@pytest.mark.skip(reason="requires PostgreSQL - pre-existing CI issue")
async def test_update_fuel_rejects_nonpositive_odometer() -> None:
    world = await _world()
    c = world["client"]
    h = {"Authorization": f"Bearer {world['token']}"}
    vid = world["vehicle_id"]
    try:
        body = {
            "fill_date": "2026-08-28",
            "odometer_km": 12000,
            "litres": 45.0,
            "price_per_litre": 2.1,
        }
        r = await c.post(f"/api/v1/vehicles/{vid}/fuel", json=body, headers=h)
        fuel_id = r.json()["id"]
        resp = await c.patch(
            f"/api/v1/vehicles/{vid}/fuel/{fuel_id}",
            json={"odometer_km": 0},
            headers=h,
        )
        assert resp.status_code == 422, resp.text
    finally:
        await c.aclose()


@pytest.mark.asyncio
@pytest.mark.skip(reason="requires PostgreSQL - pre-existing CI issue")
async def test_delete_fuel() -> None:
    world = await _world()
    c = world["client"]
    h = {"Authorization": f"Bearer {world['token']}"}
    vid = world["vehicle_id"]
    try:
        body = {
            "fill_date": "2026-08-28",
            "odometer_km": 12000,
            "litres": 45.0,
            "price_per_litre": 2.1,
        }
        r = await c.post(f"/api/v1/vehicles/{vid}/fuel", json=body, headers=h)
        fuel_id = r.json()["id"]

        resp = await c.delete(f"/api/v1/vehicles/{vid}/fuel/{fuel_id}", headers=h)
        assert resp.status_code == 204, resp.text

        resp = await c.delete(f"/api/v1/vehicles/{vid}/fuel/{fuel_id}", headers=h)
        assert resp.status_code == 404, resp.text
    finally:
        await c.aclose()


@pytest.mark.asyncio
@pytest.mark.skip(reason="requires PostgreSQL - pre-existing CI issue")
async def test_fuel_stats() -> None:
    world = await _world()
    c = world["client"]
    h = {"Authorization": f"Bearer {world['token']}"}
    vid = world["vehicle_id"]
    try:
        body = {
            "fill_date": "2026-08-28",
            "odometer_km": 12000,
            "litres": 45.0,
            "price_per_litre": 2.1,
        }
        await c.post(f"/api/v1/vehicles/{vid}/fuel", json=body, headers=h)

        resp = await c.get(f"/api/v1/vehicles/{vid}/fuel/stats", headers=h)
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["total_litres"] == 45.0
        assert data["last_log"] is not None
    finally:
        await c.aclose()


@pytest.mark.asyncio
@pytest.mark.skip(reason="requires PostgreSQL - pre-existing CI issue")
async def test_export_fuel_csv() -> None:
    world = await _world()
    c = world["client"]
    h = {"Authorization": f"Bearer {world['token']}"}
    vid = world["vehicle_id"]
    try:
        body = {
            "fill_date": "2026-08-28",
            "odometer_km": 12000,
            "litres": 45.0,
            "price_per_litre": 2.1,
        }
        await c.post(f"/api/v1/vehicles/{vid}/fuel", json=body, headers=h)

        resp = await c.get(f"/api/v1/vehicles/{vid}/fuel/export", headers=h)
        assert resp.status_code == 200, resp.text
        assert "text/csv" in resp.headers.get("content-type", "")

        resp = await c.get(f"/api/v1/vehicles/{vid}/fuel/export?fmt=zip", headers=h)
        assert resp.status_code == 200, resp.text
    finally:
        await c.aclose()


@pytest.mark.asyncio
@pytest.mark.skip(reason="requires PostgreSQL - pre-existing CI issue")
async def test_upload_fuel_receipt() -> None:
    world = await _world()
    c = world["client"]
    h = {"Authorization": f"Bearer {world['token']}"}
    vid = world["vehicle_id"]
    try:
        png = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x08\x00\x00\x00\x08"
            b"\x08\x06\x00\x00\x00\x8e\xeb}\xce"
        )
        resp = await c.post(
            f"/api/v1/vehicles/{vid}/fuel/receipt?ai=false",
            headers=h,
            files={"file": ("receipt.png", png, "image/png")},
        )
        assert resp.status_code == 201, resp.text
        assert resp.json().get("receipt_id")
    finally:
        await c.aclose()


@pytest.mark.asyncio
@pytest.mark.skip(reason="requires PostgreSQL - pre-existing CI issue")
async def test_seven_eleven_prices() -> None:
    # Stub the network fetch so no external call is made.
    import app.services.fuel_prices as fp_svc
    original = fp_svc.fetch_7eleven_prices

    async def _stub():
        return {"updated": 1700000000, "regions": []}

    fp_svc.fetch_7eleven_prices = _stub  # type: ignore[assignment]
    world = await _world()
    c = world["client"]
    h = {"Authorization": f"Bearer {world['token']}"}
    vid = world["vehicle_id"]
    try:
        resp = await c.get(
            f"/api/v1/vehicles/{vid}/fuel/prices/7eleven?fuel_type=U91&region=VIC",
            headers=h,
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["mode"] == "cheapest"
        assert resp.json()["fuel_type"] == "U91"
    finally:
        fp_svc.fetch_7eleven_prices = original  # type: ignore[assignment]
        await c.aclose()


@pytest.mark.asyncio
@pytest.mark.skip(reason="requires PostgreSQL - pre-existing CI issue")
async def test_unauthorized_rejected() -> None:
    world = await _world()
    c = world["client"]
    vid = world["vehicle_id"]
    try:
        resp = await c.get(f"/api/v1/vehicles/{vid}/fuel")
        assert resp.status_code == 401, resp.text
    finally:
        await c.aclose()
