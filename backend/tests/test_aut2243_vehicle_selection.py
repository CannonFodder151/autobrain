"""AUT-2243 multi-vehicle garage: vehicle-selection context endpoints.

Covers GET/PATCH /vehicles/selected and selected_vehicle_id surfaced on /me.
Requires a postgres DATABASE_URL (see tests/conftest.py); runs under CI's db
service like the rest of the suite.
"""

import os

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://autobrain:autobrain@localhost:5432/autobrain")
os.environ.setdefault("SECRET_KEY", "test-secret")

import uuid  # noqa: E402
from types import SimpleNamespace  # noqa: E402

import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.core.security import create_access_token, hash_password  # noqa: E402
from app.db.session import SessionLocal, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.vehicle import Vehicle  # noqa: E402


@pytest_asyncio.fixture(scope="module", autouse=True, loop_scope="session")
async def _init_schema() -> None:
    await init_db()


def _make_user(email_suffix: str | None = None) -> SimpleNamespace:
    return SimpleNamespace(
        email=f"sel-{uuid.uuid4().hex[:8]}{email_suffix or ''}@example.com",
        display_name="Selection Owner",
        nickname="Garage Car",
        make="Toyota",
        model="Corolla",
        year=2021,
        vin=f"TESTVIN{uuid.uuid4().hex[:6].upper()}",
    )


async def _seed(world: SimpleNamespace, primary: bool = False) -> None:
    async with SessionLocal() as db:
        user = User(
            email=world.email,
            display_name=world.display_name,
            hashed_password=hash_password("hunter22"),
            max_vehicles=5,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)

        vehicle = Vehicle(
            user_id=user.id,
            nickname=world.nickname,
            make=world.make,
            model=world.model,
            year=world.year,
            vin=world.vin,
            is_primary=primary,
            powertrain="ICE",
        )
        db.add(vehicle)
        await db.commit()
        await db.refresh(vehicle)

        world.user_id = user.id
        world.vehicle_id = vehicle.id
        world.token = create_access_token(user.id)


def _auth(world: SimpleNamespace) -> dict:
    return {"Authorization": f"Bearer {world.token}"}


@pytest.mark.asyncio
async def test_selected_requires_auth():
    world = _make_user()
    await _seed(world)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/api/v1/vehicles/selected")
            assert resp.status_code == 401
    finally:
        pass


@pytest.mark.asyncio
async def test_selected_resolves_primary_when_none_set():
    world = _make_user()
    await _seed(world, primary=True)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/api/v1/vehicles/selected", headers=_auth(world))
            assert resp.status_code == 200, resp.text
            body = resp.json()
            assert body["id"] == world.vehicle_id
            assert body["is_primary"] is True
    finally:
        pass


@pytest.mark.asyncio
async def test_select_and_clear_persist_on_user():
    world = _make_user()
    await _seed(world)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # select
            resp = await client.patch(
                "/api/v1/vehicles/selected",
                json={"vehicle_id": world.vehicle_id},
                headers=_auth(world),
            )
            assert resp.status_code == 200, resp.text
            body = resp.json()
            assert body["id"] == world.vehicle_id

            # /me surfaces selected_vehicle_id
            resp = await client.get("/api/v1/auth/me", headers=_auth(world))
            assert resp.status_code == 200, resp.text
            assert resp.json()["selected_vehicle_id"] == world.vehicle_id

            # clearing returns fallback (the same sole vehicle)
            resp = await client.patch(
                "/api/v1/vehicles/selected",
                json={"vehicle_id": None},
                headers=_auth(world),
            )
            assert resp.status_code == 200, resp.text
            assert resp.json()["id"] == world.vehicle_id
    finally:
        pass


@pytest.mark.asyncio
async def test_select_rejects_inaccessible_vehicle():
    owner = _make_user()
    other = _make_user()
    await _seed(owner)
    await _seed(other)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.patch(
                "/api/v1/vehicles/selected",
                json={"vehicle_id": owner.vehicle_id},
                headers=_auth(other),
            )
            assert resp.status_code == 404, resp.text
    finally:
        pass
