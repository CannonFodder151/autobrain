"""AUT-404 / AUT-1888: cross-vehicle household aggregate dashboard.

Dashboard totals equal the sum of per-vehicle analytics for the same vehicle
set (all-time range, the only range the per-vehicle endpoint supports).
Previously skipped as test_analytics_cross_vehicle_aggregate_not_implemented.
"""

import os

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://autobrain:autobrain@localhost:5432/autobrain")
os.environ.setdefault("SECRET_KEY", "test-secret")

import uuid  # noqa: E402
from datetime import date, timedelta  # noqa: E402

import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.core.security import create_access_token, hash_password  # noqa: E402
from app.db.session import SessionLocal, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.fuel import FuelLog  # noqa: E402
from app.models.mod import Modification  # noqa: E402
from app.models.service import ServiceRecord  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.vehicle import Vehicle  # noqa: E402


@pytest_asyncio.fixture(scope="module", autouse=True, loop_scope="session")
async def _init_schema() -> None:
    await init_db()


def _today() -> date:
    return date.today()


def _fuel(vehicle_id: str, days_ago: int, odometer_km: int, total_cost: float) -> FuelLog:
    return FuelLog(
        vehicle_id=vehicle_id,
        fill_date=_today() - timedelta(days=days_ago),
        odometer_km=odometer_km,
        litres=40,
        price_per_litre=1.8,
        total_cost=total_cost,
        l_per_100km=10.0,
    )


def _service(vehicle_id: str, days_ago: int, cost: float) -> ServiceRecord:
    return ServiceRecord(
        vehicle_id=vehicle_id,
        service_date=_today() - timedelta(days=days_ago),
        odometer_km=10000,
        service_type="scheduled",
        cost=cost,
        status="completed",
    )


def _mod(vehicle_id: str, days_ago: int, cost: float) -> Modification:
    return Modification(
        vehicle_id=vehicle_id,
        name="Exhaust",
        category="exhaust",
        cost=cost,
        install_date=_today() - timedelta(days=days_ago),
    )


async def _make_household(vehicle_specs: list[dict]) -> dict:
    """Create a user, one vehicle per spec, seed records, return world dict."""
    suffix = uuid.uuid4().hex[:8]
    async with SessionLocal() as db:
        user = User(
            email=f"fleet-{suffix}@example.com",
            display_name="Fleet Owner",
            hashed_password=hash_password("hunter22"),
            max_vehicles=3,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)

        vehicles = []
        for spec in vehicle_specs:
            vehicle = Vehicle(
                user_id=user.id,
                nickname=spec["nickname"],
                make="Toyota",
                model="Corolla",
                year=2021,
                odometer_km=64000,
                condition="good",
                vin=f"FLEET{suffix[:4]}{len(vehicles)}".upper(),
                rego=f"FL{suffix[:4]}{len(vehicles)}".upper(),
                powertrain="ICE",
            )
            db.add(vehicle)
            await db.commit()
            await db.refresh(vehicle)
            vehicles.append(vehicle)

            rows = []
            for f in spec.get("fuel", []):
                rows.append(_fuel(vehicle.id, **f))
            for s in spec.get("services", []):
                rows.append(_service(vehicle.id, **s))
            for m in spec.get("mods", []):
                rows.append(_mod(vehicle.id, **m))
            if rows:
                db.add_all(rows)
                await db.commit()

        token = create_access_token(user.id)
        data = {
            "user_id": user.id,
            "token": token,
            "vehicles": vehicles,
        }
    data["client"] = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    return data


def _auth(world: dict) -> dict:
    return {"Authorization": f"Bearer {world['token']}"}


@pytest.mark.asyncio
async def test_household_dashboard_totals_equal_sum_of_per_vehicle_analytics():
    world = await _make_household([
        {
            "nickname": "Family Hatch",
            "fuel": [
                {"days_ago": 50, "odometer_km": 10000, "total_cost": 72.0},
                {"days_ago": 30, "odometer_km": 12000, "total_cost": 72.0},
                {"days_ago": 10, "odometer_km": 14000, "total_cost": 72.0},
            ],
            "services": [
                {"days_ago": 90, "cost": 300.0},
                {"days_ago": 20, "cost": 250.0},
            ],
            "mods": [{"days_ago": 40, "cost": 1200.0}],
        },
        {
            "nickname": "Runabout",
            "fuel": [
                {"days_ago": 60, "odometer_km": 5000, "total_cost": 50.0},
                {"days_ago": 20, "odometer_km": 8000, "total_cost": 50.0},
            ],
            "services": [{"days_ago": 100, "cost": 200.0}],
            "mods": [{"days_ago": 5, "cost": 500.0}],
        },
    ])
    try:
        headers = _auth(world)
        dash = await world["client"].get(
            f"/api/v1/households/{world['user_id']}/dashboard", headers=headers
        )
        assert dash.status_code == 200, dash.text
        dashboard = dash.json()

        assert dashboard["vehicle_count"] == 2

        expected = {
            "fuel_total": 0.0,
            "service_total": 0.0,
            "mod_total": 0.0,
            "parts_total": 0.0,
            "total_cost_of_ownership": 0.0,
            "total_km_tracked": 0.0,
            "count_fuel": 0,
            "count_services": 0,
            "count_mods": 0,
        }
        for vehicle in world["vehicles"]:
            resp = await world["client"].get(
                f"/api/v1/vehicles/{vehicle.id}/analytics", headers=headers
            )
            assert resp.status_code == 200, resp.text
            summary = resp.json()["summary"]
            for key in expected:
                expected[key] += summary[key]

        totals = dashboard["totals"]
        for key, value in expected.items():
            assert totals[key] == value, f"{key}: {totals[key]} != {value}"

        # Sanity: TCO is the three spend totals summed.
        assert totals["total_cost_of_ownership"] == (
            totals["fuel_total"] + totals["service_total"] + totals["mod_total"]
        )
    finally:
        await world["client"].aclose()


@pytest.mark.asyncio
async def test_household_dashboard_requires_auth():
    world = await _make_household([
        {"nickname": "Lone Car", "fuel": [], "services": [], "mods": []},
    ])
    try:
        anon = await world["client"].get(
            f"/api/v1/households/{world['user_id']}/dashboard"
        )
        assert anon.status_code == 401
    finally:
        await world["client"].aclose()


@pytest.mark.asyncio
async def test_household_dashboard_forbidden_for_other_user():
    owner = await _make_household([
        {"nickname": "Owned Car", "fuel": [], "services": [], "mods": []},
    ])
    other = await _make_household([
        {"nickname": "Other Car", "fuel": [], "services": [], "mods": []},
    ])
    try:
        resp = await owner["client"].get(
            f"/api/v1/households/{other['user_id']}/dashboard", headers=_auth(owner)
        )
        assert resp.status_code == 403, resp.text
    finally:
        await owner["client"].aclose()
        await other["client"].aclose()


@pytest.mark.asyncio
async def test_household_dashboard_unknown_user_returns_404():
    world = await _make_household([
        {"nickname": "Car", "fuel": [], "services": [], "mods": []},
    ])
    try:
        resp = await world["client"].get(
            "/api/v1/households/00000000-0000-0000-0000-000000000000/dashboard",
            headers=_auth(world),
        )
        assert resp.status_code == 404, resp.text
    finally:
        await world["client"].aclose()
