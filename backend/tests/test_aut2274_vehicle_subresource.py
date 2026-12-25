"""AUT-2274: coverage for uncovered vehicle sub-resource routes.

Routes exercised: GET /vehicles/{id}/resale, GET /vehicles/{id}/resale-valuations,
GET /vehicles/{id}/timeline, POST /vehicles/rego-lookup (free-plan guard).
"""

import os
import uuid

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test-user:test-password@postgres:5432/autobrain")
os.environ.setdefault("SECRET_KEY", "test-secret")

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.core.security import create_access_token, hash_password  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.vehicle import Vehicle  # noqa: E402


async def _user(db, email, role="user", free=False):
    u = User(email=email, display_name="U", hashed_password=hash_password("hunter22"),
             max_vehicles=3, role=role, free_account=free)
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return u


@pytest.mark.asyncio
async def test_resale_alias_returns_sample_for_demo() -> None:
    suffix = uuid.uuid4().hex[:8]
    async with SessionLocal() as db:
        user = await _user(db, f"demo-{suffix}@example.com", role="demo", free=True)
        vehicle = Vehicle(user_id=user.id, nickname="Demo car", make="Toyota", model="Corolla", year=2020)
        db.add(vehicle)
        await db.commit()
        await db.refresh(vehicle)
        token = create_access_token(user.id)
        vid = vehicle.id
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await client.get(f"/api/v1/vehicles/{vid}/resale", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 200, r.text
        assert r.json()["model"] == "demo-sample"


@pytest.mark.asyncio
async def test_resale_valuations_history_empty() -> None:
    suffix = uuid.uuid4().hex[:8]
    async with SessionLocal() as db:
        user = await _user(db, f"u-{suffix}@example.com")
        vehicle = Vehicle(user_id=user.id, nickname="Car")
        db.add(vehicle)
        await db.commit()
        await db.refresh(vehicle)
        token = create_access_token(user.id)
        vid = vehicle.id
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await client.get(f"/api/v1/vehicles/{vid}/resale-valuations", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 200, r.text
        assert r.json() == []


@pytest.mark.asyncio
async def test_timeline_returns_list() -> None:
    suffix = uuid.uuid4().hex[:8]
    async with SessionLocal() as db:
        user = await _user(db, f"u2-{suffix}@example.com")
        vehicle = Vehicle(user_id=user.id, nickname="Car")
        db.add(vehicle)
        await db.commit()
        await db.refresh(vehicle)
        token = create_access_token(user.id)
        vid = vehicle.id
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await client.get(f"/api/v1/vehicles/{vid}/timeline", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 200, r.text
        assert isinstance(r.json(), list)


@pytest.mark.asyncio
async def test_rego_lookup_free_plan_forbidden() -> None:
    suffix = uuid.uuid4().hex[:8]
    async with SessionLocal() as db:
        user = await _user(db, f"free-{suffix}@example.com", free=True)
        token = create_access_token(user.id)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await client.post("/api/v1/vehicles/rego-lookup", json={"rego": "ABC123", "jurisdiction": "AU",
                                                                    "state": "NSW"}, headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 403, r.text
