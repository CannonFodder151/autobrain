"""AUT-2441 / AUT-2439: pagination + coarse-grained GPS privacy on fleet endpoints."""

import os

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test-user:test-password@postgres:5432/autobrain")
os.environ.setdefault("SECRET_KEY", "test-secret")

import uuid  # noqa: E402

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.core.security import create_access_token, hash_password  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.vehicle import Vehicle  # noqa: E402
from app.models.fleet import FleetTelemetrySample, FleetAlert  # noqa: E402


async def _user(db, email, privacy="exact"):
    u = User(email=email, display_name=email, hashed_password=hash_password("hunter22"),
             max_vehicles=5, gps_privacy_mode=privacy)
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return u


async def _vehicle(db, user, nickname="Car"):
    v = Vehicle(user_id=user.id, nickname=nickname, rego="TOY123")
    db.add(v)
    await db.commit()
    await db.refresh(v)
    return v


async def _sample(db, vehicle, lat, lon):
    s = FleetTelemetrySample(vehicle_id=vehicle.id, t0=__import__("datetime").datetime.now(
        __import__("datetime").timezone.utc), lat=lat, lon=lon, status="driving")
    db.add(s)
    await db.commit()
    await db.refresh(s)
    return s


@pytest.mark.asyncio
async def test_fleet_vehicles_pagination_limit_offset():
    s = uuid.uuid4().hex[:8]
    async with SessionLocal() as db:
        u = await _user(db, f"u{s}@example.com")
        for i in range(5):
            await _vehicle(db, u, f"Car{i}")
        token = create_access_token(u.id)
    c = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    try:
        hdrs = {"Authorization": f"Bearer {token}"}
        r1 = await c.get("/api/fleet/vehicles?limit=2&offset=0", headers=hdrs)
        assert r1.status_code == 200, r1.text
        p1 = r1.json()
        assert len(p1["items"]) == 2
        assert p1["total"] == 5
        assert p1["has_more"] is True
        r2 = await c.get("/api/fleet/vehicles?limit=2&offset=4", headers=hdrs)
        p2 = r2.json()
        assert len(p2["items"]) == 1
        assert p2["has_more"] is False
    finally:
        await c.aclose()


@pytest.mark.asyncio
async def test_fleet_vehicles_coarse_rounds_lat_lon():
    s = uuid.uuid4().hex[:8]
    async with SessionLocal() as db:
        u = await _user(db, f"c{s}@example.com", privacy="coarse")
        v = await _vehicle(db, u)
        await _sample(db, v, 37.7749, -122.4194)
        token = create_access_token(u.id)
    c = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    try:
        hdrs = {"Authorization": f"Bearer {token}"}
        r = await c.get("/api/fleet/vehicles", headers=hdrs)
        assert r.status_code == 200, r.text
        item = r.json()["items"][0]
        assert item["lat"] == round(37.7749, 1)
        assert item["lon"] == round(-122.4194, 1)
    finally:
        await c.aclose()


@pytest.mark.asyncio
async def test_fleet_vehicles_exact_exposes_lat_lon():
    s = uuid.uuid4().hex[:8]
    async with SessionLocal() as db:
        u = await _user(db, f"e{s}@example.com", privacy="exact")
        v = await _vehicle(db, u)
        await _sample(db, v, 37.7749, -122.4194)
        token = create_access_token(u.id)
    c = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    try:
        hdrs = {"Authorization": f"Bearer {token}"}
        r = await c.get("/api/fleet/vehicles", headers=hdrs)
        item = r.json()["items"][0]
        assert item["lat"] == 37.7749
        assert item["lon"] == -122.4194
    finally:
        await c.aclose()


@pytest.mark.asyncio
async def test_fleet_alerts_pagination():
    s = uuid.uuid4().hex[:8]
    async with SessionLocal() as db:
        u = await _user(db, f"a{s}@example.com")
        v = await _vehicle(db, u)
        from datetime import datetime, timezone
        for _ in range(4):
            db.add(FleetAlert(vehicle_id=v.id, type="speeding", severity="info", ts=datetime.now(timezone.utc)))
        await db.commit()
        token = create_access_token(u.id)
    c = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    try:
        hdrs = {"Authorization": f"Bearer {token}"}
        r = await c.get("/api/fleet/alerts?limit=2&offset=0", headers=hdrs)
        assert r.status_code == 200, r.text
        p = r.json()
        assert len(p["items"]) == 2
        assert p["total"] == 4
        assert p["has_more"] is True
    finally:
        await c.aclose()
