"""AUT-2151 coverage gap: vehicle sub-resource route GET /vehicles/{vehicle_id}/analytics."""

import os

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://autobrain:autobrain@localhost:5432/autobrain")
os.environ.setdefault("SECRET_KEY", "test-secret")

import uuid  # noqa: E402
from datetime import date, timedelta  # noqa: E402
from types import SimpleNamespace  # noqa: E402

import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.core.security import create_access_token, hash_password  # noqa: E402
from app.db.session import SessionLocal, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.diagnostic import Diagnostic  # noqa: E402
from app.models.fuel import FuelLog  # noqa: E402
from app.models.mod import Modification  # noqa: E402
from app.models.service import ServiceRecord  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.vehicle import Vehicle  # noqa: E402


@pytest_asyncio.fixture(scope="module", autouse=True, loop_scope="session")
async def _init_schema() -> None:
    await init_db()


def _make_vehicle(role: str = "user", free_account: bool = False) -> SimpleNamespace:
    today = date.today()
    return SimpleNamespace(
        email=f"analytics-{uuid.uuid4().hex[:8]}@example.com",
        role=role,
        free_account=free_account,
        nickname="Analytics Test",
        make="Toyota",
        model="Corolla",
        year=2021,
        odometer_km=64000,
        condition="good",
        vin=f"TESTVIN{uuid.uuid4().hex[:6].upper()}",
        rego=f"AN{uuid.uuid4().hex[:4].upper()}",
    )


async def _seed(world: SimpleNamespace) -> None:
    async with SessionLocal() as db:
        user = User(
            email=world.email,
            display_name="Analytics Owner",
            hashed_password=hash_password("hunter22"),
            role=world.role,
            free_account=world.free_account,
            max_vehicles=3,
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
            odometer_km=world.odometer_km,
            condition=world.condition,
            vin=world.vin,
            rego=world.rego,
            powertrain="ICE",
        )
        db.add(vehicle)
        await db.commit()
        await db.refresh(vehicle)

        today = date.today()
        db.add_all([
            FuelLog(
                vehicle_id=vehicle.id,
                fill_date=today - timedelta(days=50),
                odometer_km=50000,
                litres=40,
                price_per_litre=1.8,
                total_cost=72.0,
                l_per_100km=10.0,
            ),
            ServiceRecord(
                vehicle_id=vehicle.id,
                service_date=today - timedelta(days=90),
                odometer_km=50000,
                service_type="scheduled",
                cost=300.0,
                status="completed",
            ),
            Modification(
                vehicle_id=vehicle.id,
                name="Exhaust",
                category="exhaust",
                cost=1200.0,
                install_date=today - timedelta(days=40),
            ),
            Diagnostic(
                vehicle_id=vehicle.id,
                symptoms="noise",
                ai_response="{}",
                severity="low",
                status="open",
            ),
        ])
        await db.commit()

        world.user_id = user.id
        world.vehicle_id = vehicle.id
        world.token = create_access_token(user.id)


def _auth(world: SimpleNamespace) -> dict:
    return {"Authorization": f"Bearer {world.token}"}


@pytest.mark.asyncio
async def test_analytics_requires_auth():
    world = _make_vehicle()
    await _seed(world)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get(f"/api/v1/vehicles/{world.vehicle_id}/analytics")
            assert resp.status_code == 401
    finally:
        pass


@pytest.mark.asyncio
async def test_analytics_enforces_ownership():
    owner = _make_vehicle()
    other = _make_vehicle()
    await _seed(owner)
    await _seed(other)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get(
                f"/api/v1/vehicles/{owner.vehicle_id}/analytics", headers=_auth(other)
            )
            assert resp.status_code == 404
    finally:
        pass


@pytest.mark.asyncio
async def test_analytics_owner_receives_200_with_summary():
    world = _make_vehicle()
    await _seed(world)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get(
                f"/api/v1/vehicles/{world.vehicle_id}/analytics", headers=_auth(world)
            )
            assert resp.status_code == 200, resp.text
            body = resp.json()
            assert set(body.keys()) == {"summary", "monthly", "forecast", "insights"}
            summary = body["summary"]
            assert set(summary.keys()) == {
                "fuel_total",
                "service_total",
                "mod_total",
                "parts_total",
                "total_cost_of_ownership",
                "cost_per_km",
                "total_km_tracked",
                "count_fuel",
                "count_services",
                "count_mods",
            }
            assert summary["count_fuel"] >= 1
            assert summary["count_services"] >= 1
            assert summary["count_mods"] >= 1
            assert isinstance(body["insights"], list)
    finally:
        pass
