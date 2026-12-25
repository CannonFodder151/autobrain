"""AUT-2045: OBD2 diagnostics -> parts recommendation engine.

Tests that unresolved OBD fault codes map to recommended replacement parts
with fitment confidence, and that a recommended part can be added to cart.
"""

import os

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://autobrain:autobrain@localhost:5432/autobrain")
os.environ.setdefault("SECRET_KEY", "test-secret")

import uuid  # noqa: E402

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.core.security import create_access_token, hash_password  # noqa: E402
from app.db.session import SessionLocal, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.vehicle import Vehicle  # noqa: E402


async def _setup(*, obd_enabled: bool = True, with_vin: bool = False) -> dict:
    suffix = uuid.uuid4().hex[:8]
    async with SessionLocal() as db:
        user = User(
            email=f"obd-rec-{suffix}@example.com",
            display_name="Owner",
            hashed_password=hash_password("hunter22"),
            max_vehicles=3,
            obd_enabled=obd_enabled,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        vehicle = Vehicle(
            user_id=user.id,
            nickname="Whip",
            vin="1HGCM82633A123456" if with_vin else None,
            make="Honda",
            model="Accord",
            year=2012,
            engine="2.4L",
        )
        db.add(vehicle)
        await db.commit()
        await db.refresh(vehicle)
        token = create_access_token(user.id)
        vehicle_id = vehicle.id
    client = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    return {"client": client, "token": token, "vehicle_id": vehicle_id}


@pytest.mark.asyncio
async def test_recommendations_map_codes_to_parts() -> None:
    await init_db()
    world = await _setup(with_vin=True)
    headers = {"Authorization": f"Bearer {world['token']}"}
    client: AsyncClient = world["client"]
    base = f"/api/v1/vehicles/{world['vehicle_id']}/obd"

    for code in ("P0420", "P0301"):
        r = await client.post(f"{base}/codes", json={"code": code}, headers=headers)
        assert r.status_code == 201, r.text

    r = await client.get(f"{base}/recommendations", headers=headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["vehicle_id"] == world["vehicle_id"]
    assert body["fitment_basis"] == "vin"
    names = [rec["name"] for rec in body["recommendations"]]
    assert "Catalytic converter" in names or "O2 sensor" in names
    for rec in body["recommendations"]:
        assert 0.0 <= rec["fitment_confidence"] <= 1.0
        assert rec["fitment_confidence"] == 0.95


@pytest.mark.asyncio
async def test_add_recommended_part_to_cart() -> None:
    await init_db()
    world = await _setup(with_vin=True)
    headers = {"Authorization": f"Bearer {world['token']}"}
    client: AsyncClient = world["client"]
    base = f"/api/v1/vehicles/{world['vehicle_id']}/obd"

    r = await client.post(
        f"{base}/recommendations/add-to-cart",
        json={"name": "O2 sensor", "part_number": "DENSO 234-4505", "estimated_cost": 140.0},
        headers=headers,
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["name"] == "O2 sensor"
    assert body["cart_url"] == f"/vehicles/{world['vehicle_id']}/parts"
    assert body["part_id"]

    # part persisted to inventory
    parts = await client.get(f"/api/v1/vehicles/{world['vehicle_id']}/parts", headers=headers)
    assert parts.status_code == 200
    assert any(p["name"] == "O2 sensor" for p in parts.json())
