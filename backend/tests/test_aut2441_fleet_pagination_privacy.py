"""AUT-2441: pagination + coarse-grained GPS privacy on fleet endpoints."""

import os

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./.aut2441_test.db"
os.environ["SECRET_KEY"] = "test-secret"


import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.core.security import create_access_token, hash_password  # noqa: E402
from app.db.session import SessionLocal, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.vehicle import Vehicle  # noqa: E402
from app.models.fleet import FleetTelemetrySample  # noqa: E402
from datetime import datetime, timezone  # noqa: E402


@pytest_asyncio.fixture(scope="module", autouse=True, loop_scope="session")
async def _init_schema():
    await init_db()


async def _seed(user_email: str = "owner@example.com", privacy: str = "exact") -> dict:
    async with SessionLocal() as db:
        user = User(email=user_email, display_name="Owner", hashed_password=hash_password("hunter22"))
        db.add(user)
        await db.commit()
        await db.refresh(user)
        vehicles = []
        for i in range(3):
            v = Vehicle(user_id=user.id, nickname=f"Car {i}", location_privacy=privacy)
            db.add(v)
            await db.commit()
            await db.refresh(v)
            sample = FleetTelemetrySample(
                vehicle_id=v.id, t0=datetime.now(timezone.utc),
                lat=12.3456789, lon=-98.7654321, speed_kph=40.0, status="moving",
            )
            db.add(sample)
            await db.commit()
            vehicles.append(v)
        return {"user_id": user.id, "token": create_access_token(user.id), "vehicles": vehicles}


@pytest.mark.asyncio
async def test_pagination_vehicles():
    world = await _seed()
    headers = {"Authorization": f"Bearer {world['token']}"}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r1 = await client.get("/api/fleet/vehicles", params={"limit": 2, "offset": 0}, headers=headers)
        assert r1.status_code == 200, r1.text
        b1 = r1.json()
        assert len(b1["items"]) == 2
        assert b1["limit"] == 2 and b1["offset"] == 0
        assert b1["has_more"] is True

        r2 = await client.get("/api/fleet/vehicles", params={"limit": 2, "offset": 2}, headers=headers)
        assert r2.status_code == 200, r2.text
        b2 = r2.json()
        assert len(b2["items"]) == 1
        assert b2["has_more"] is False

        r3 = await client.get("/api/fleet/vehicles", params={"limit": 2, "offset": 10}, headers=headers)
        assert r3.json()["items"] == []
        assert r3.json()["has_more"] is False


@pytest.mark.asyncio
async def test_pagination_alerts():
    world = await _seed("alerts@example.com")
    headers = {"Authorization": f"Bearer {world['token']}"}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await client.get("/api/fleet/alerts", params={"limit": 5, "offset": 0}, headers=headers)
        assert r.status_code == 200, r.text
        b = r.json()
        assert b["items"] == [] or isinstance(b["items"], list)
        assert b["has_more"] is False


@pytest.mark.asyncio
async def test_coarse_privacy_rounds_coords():
    world = await _seed("coarse@example.com", privacy="coarse")
    headers = {"Authorization": f"Bearer {world['token']}"}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await client.get("/api/fleet/vehicles", params={"limit": 1, "offset": 0}, headers=headers)
        assert r.status_code == 200, r.text
        item = r.json()["items"][0]
        assert item["location_privacy"] == "coarse"
        assert item["lat"] == round(12.3456789, 2)
        assert item["lon"] == round(-98.7654321, 2)


@pytest.mark.asyncio
async def test_exact_privacy_keeps_coords():
    world = await _seed("exact@example.com", privacy="exact")
    headers = {"Authorization": f"Bearer {world['token']}"}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await client.get("/api/fleet/vehicles", params={"limit": 1, "offset": 0}, headers=headers)
        item = r.json()["items"][0]
        assert item["location_privacy"] == "exact"
        assert item["lat"] == 12.3456789
        assert item["lon"] == -98.7654321


@pytest.mark.asyncio
async def test_limit_validation():
    world = await _seed("limit@example.com")
    headers = {"Authorization": f"Bearer {world['token']}"}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await client.get("/api/fleet/vehicles", params={"limit": 101, "offset": 0}, headers=headers)
        assert r.status_code == 422
