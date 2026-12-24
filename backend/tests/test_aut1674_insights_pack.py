"""AUT-1674 / AUT-405 Phase 0: insights pack readiness, API, PDF and parity tests."""

import os

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://autobrain:autobrain@localhost:5432/autobrain")
os.environ.setdefault("SECRET_KEY", "test-secret")

import json  # noqa: E402
import uuid  # noqa: E402
from datetime import date, datetime, timedelta, timezone  # noqa: E402
from types import SimpleNamespace  # noqa: E402

import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from pypdf import PdfReader  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.core.security import create_access_token, hash_password  # noqa: E402
from app.db.session import SessionLocal, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.diagnostic import Diagnostic  # noqa: E402
from app.models.fuel import FuelLog  # noqa: E402
from app.models.market_listing import MarketListingCache  # noqa: E402
from app.models.mod import Modification  # noqa: E402
from app.models.service import ServiceRecord  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.valuation import ValuationSnapshot  # noqa: E402
from app.models.vehicle import Vehicle  # noqa: E402
from app.services.insights_pack import (  # noqa: E402
    DISCLAIMER,
    SCHEMA_VERSION,
    compute_readiness,
)
from app.services.rate_limit import require_ai_rate_limit  # noqa: E402


@pytest_asyncio.fixture(scope="module", autouse=True, loop_scope="session")
async def _init_schema() -> None:
    await init_db()


@pytest.fixture(autouse=True)
def _enable_flag(monkeypatch):
    monkeypatch.setattr(settings, "INSIGHTS_PACK_ENABLED", True)


def _svc(days_ago: int, today: date = date(2026, 12, 20)):
    return SimpleNamespace(
        service_date=today - timedelta(days=days_ago),
        status="completed",
    )


def _fuel(days_ago: int, l_per_100km=None, odo=10000, today: date = date(2026, 12, 20)):
    return SimpleNamespace(
        fill_date=today - timedelta(days=days_ago),
        l_per_100km=l_per_100km,
        odometer_km=odo,
    )


def _diag(severity: str, status: str = "open"):
    return SimpleNamespace(severity=severity, status=status)


def _factor(readiness: dict, factor_id: str) -> dict:
    return next(f for f in readiness["factors"] if f["id"] == factor_id)


def test_readiness_no_records_is_low_confidence_and_explains_missing_data():
    r = compute_readiness([], [], [], [], today=date(2026, 12, 20))
    assert r["score"] == 22
    assert r["score_label"] == "heuristic"
    assert r["confidence"] == "low"
    assert "0 completed service(s)" in r["confidence_basis"]
    assert _factor(r, "service_history")["points"] == 0
    assert _factor(r, "service_history")["impact"] == "negative"
    assert _factor(r, "open_diagnostics")["points"] == 15
    assert _factor(r, "open_diagnostics")["impact"] == "neutral"
    assert _factor(r, "fuel_efficiency_trend")["points"] == 7
    assert _factor(r, "fuel_efficiency_trend")["impact"] == "neutral"
    assert _factor(r, "documentation_completeness")["points"] == 0
    assert sum(f["points"] for f in r["factors"]) == r["score"]


def test_readiness_recent_services_award_top_points():
    services = [_svc(500), _svc(100)]
    r = compute_readiness(services, [], [], [], today=date(2026, 12, 20))
    f = _factor(r, "service_history")
    assert f["points"] == 40
    assert f["impact"] == "positive"
    assert f["source"] == "service_records"

    old_recent = compute_readiness([_svc(700), _svc(500)], [], [], [], today=date(2026, 12, 20))
    assert _factor(old_recent, "service_history")["points"] == 30
    one_recent = compute_readiness([_svc(400), _svc(1000)], [], [], [], today=date(2026, 12, 20))
    assert _factor(one_recent, "service_history")["points"] == 20
    all_old = compute_readiness([_svc(1000)], [], [], [], today=date(2026, 12, 20))
    assert _factor(all_old, "service_history")["points"] == 10


def test_readiness_open_high_and_critical_diagnostics():
    high = compute_readiness([], [], [], [_diag("high")], today=date(2026, 12, 20))
    f_high = _factor(high, "open_diagnostics")
    assert f_high["points"] == 10
    assert f_high["impact"] == "neutral"

    critical = compute_readiness(
        [], [], [], [_diag("critical"), _diag("low", status="resolved")],
        today=date(2026, 12, 20),
    )
    f_crit = _factor(critical, "open_diagnostics")
    assert f_crit["points"] == 0
    assert f_crit["impact"] == "negative"

    resolved = compute_readiness([], [], [], [_diag("high", status="resolved")], today=date(2026, 12, 20))
    assert _factor(resolved, "open_diagnostics")["points"] == 25
    assert _factor(resolved, "open_diagnostics")["impact"] == "positive"


def test_readiness_fuel_efficiency_improving_worsening_and_neutral():
    improving = [_fuel(50, 10), _fuel(40, 10), _fuel(30, 8), _fuel(20, 8.2)]
    r_imp = compute_readiness([], improving, [], [], today=date(2026, 12, 20))
    assert _factor(r_imp, "fuel_efficiency_trend")["points"] == 15
    assert _factor(r_imp, "fuel_efficiency_trend")["impact"] == "positive"

    worsening = [_fuel(50, 8), _fuel(40, 8), _fuel(30, 10), _fuel(20, 10.2)]
    r_worse = compute_readiness([], worsening, [], [], today=date(2026, 12, 20))
    assert _factor(r_worse, "fuel_efficiency_trend")["points"] == 3
    assert _factor(r_worse, "fuel_efficiency_trend")["impact"] == "negative"

    neutral = [_fuel(50, 10), _fuel(40, 10), _fuel(30, 10), _fuel(20, 10)]
    r_flat = compute_readiness([], neutral, [], [], today=date(2026, 12, 20))
    assert _factor(r_flat, "fuel_efficiency_trend")["points"] == 10
    assert _factor(r_flat, "fuel_efficiency_trend")["impact"] == "neutral"

    low = [_fuel(50, 10), _fuel(40, 9), _fuel(30, 8)]
    r_low = compute_readiness([], low, [], [], today=date(2026, 12, 20))
    assert _factor(r_low, "fuel_efficiency_trend")["points"] == 7
    assert r_low["confidence"] == "medium"


def test_readiness_documentation_completeness_full_points():
    fuel = [
        _fuel(100, 10, odo=10000), _fuel(80, 10, odo=10200),
        _fuel(60, 10, odo=10400), _fuel(50, 10, odo=11000),
    ]
    mods = [SimpleNamespace(name="Exhaust")]
    services = [_svc(60), _svc(40)]
    r = compute_readiness(services, fuel, mods, [_diag("low")], today=date(2026, 12, 20))
    f = _factor(r, "documentation_completeness")
    assert f["points"] == 20
    assert f["impact"] == "positive"
    assert r["confidence"] == "high"


async def _make_world(*, role: str = "user", free_account: bool = False) -> dict:
    suffix = uuid.uuid4().hex[:8]
    async with SessionLocal() as db:
        user = User(
            email=f"insights-{suffix}@example.com",
            display_name="Insights Owner",
            hashed_password=hash_password("hunter22"),
            role=role,
            free_account=free_account,
            max_vehicles=3,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        vehicle = Vehicle(
            user_id=user.id,
            nickname="Insights Test",
            make="Toyota",
            model="Corolla",
            year=2021,
            odometer_km=64000,
            condition="good",
            vin=f"TESTVIN{suffix}".upper(),
            rego=f"INS{suffix[:4]}".upper(),
            powertrain="ICE",
        )
        db.add(vehicle)
        await db.commit()
        await db.refresh(vehicle)
        token = create_access_token(user.id)
        data = {
            "user_id": user.id,
            "email": user.email,
            "display_name": user.display_name,
            "token": token,
            "vehicle_id": vehicle.id,
            "vin": vehicle.vin,
            "rego": vehicle.rego,
        }
    data["client"] = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    return data


def _auth(world: dict) -> dict:
    return {"Authorization": f"Bearer {world['token']}"}


async def _add_rich_records(vehicle_id: str) -> None:
    today = date.today()
    async with SessionLocal() as db:
        db.add_all([
            FuelLog(vehicle_id=vehicle_id, fill_date=today - timedelta(days=50),
                    odometer_km=50000, litres=40, price_per_litre=1.8, total_cost=72.0,
                    l_per_100km=10.0),
            FuelLog(vehicle_id=vehicle_id, fill_date=today - timedelta(days=30),
                    odometer_km=52000, litres=40, price_per_litre=1.8, total_cost=72.0,
                    l_per_100km=9.8),
            FuelLog(vehicle_id=vehicle_id, fill_date=today - timedelta(days=10),
                    odometer_km=54000, litres=40, price_per_litre=1.8, total_cost=72.0,
                    l_per_100km=8.0),
            ServiceRecord(vehicle_id=vehicle_id, service_date=today - timedelta(days=90),
                          odometer_km=50000, service_type="scheduled", cost=300.0,
                          status="completed"),
            ServiceRecord(vehicle_id=vehicle_id, service_date=today - timedelta(days=20),
                          odometer_km=53500, service_type="scheduled", cost=250.0,
                          status="completed"),
            ServiceRecord(vehicle_id=vehicle_id, service_date=today + timedelta(days=60),
                          odometer_km=60000, service_type="scheduled", cost=400.0,
                          status="scheduled"),
            Modification(vehicle_id=vehicle_id, name="Exhaust", category="exhaust",
                         cost=1200.0, install_date=today - timedelta(days=40)),
            Diagnostic(vehicle_id=vehicle_id, symptoms="noise", ai_response="{}",
                       severity="low", status="open"),
        ])
        await db.commit()


@pytest.mark.asyncio
async def test_insights_pack_requires_auth_and_ownership():
    world = await _make_world()
    other = await _make_world()
    try:
        anon = await world["client"].get(f"/api/v1/vehicles/{world['vehicle_id']}/insights-pack")
        assert anon.status_code == 401

        forbidden = await other["client"].get(
            f"/api/v1/vehicles/{world['vehicle_id']}/insights-pack", headers=_auth(other)
        )
        assert forbidden.status_code == 404

        export_forbidden = await other["client"].get(
            f"/api/v1/vehicles/{world['vehicle_id']}/insights-pack/export?format=pdf",
            headers=_auth(other),
        )
        assert export_forbidden.status_code == 404
    finally:
        await world["client"].aclose()
        await other["client"].aclose()


@pytest.mark.asyncio
async def test_insights_pack_flag_off_returns_404(monkeypatch):
    world = await _make_world()
    try:
        monkeypatch.setattr(settings, "INSIGHTS_PACK_ENABLED", False)
        r1 = await world["client"].get(
            f"/api/v1/vehicles/{world['vehicle_id']}/insights-pack", headers=_auth(world)
        )
        r2 = await world["client"].get(
            f"/api/v1/vehicles/{world['vehicle_id']}/insights-pack/export?format=pdf",
            headers=_auth(world),
        )
        assert r1.status_code == 404
        assert r2.status_code == 404
    finally:
        await world["client"].aclose()


@pytest.mark.asyncio
async def test_insights_pack_free_account_gets_fallback_drivers():
    world = await _make_world(free_account=True)
    try:
        resp = await world["client"].get(
            f"/api/v1/vehicles/{world['vehicle_id']}/insights-pack", headers=_auth(world)
        )
        assert resp.status_code == 200
        pack = resp.json()
        assert pack["schema_version"] == SCHEMA_VERSION
        assert pack["sample"] is False
        assert pack["disclaimer"] == DISCLAIMER
        val = pack["valuation"]
        assert val["source"] == "rule_fallback"
        assert val["estimate_label"] == "estimate"
        assert val["confidence"] == "heuristic"
        assert val["trend"] == []
        assert val["trend_status"] == "insufficient_history"
        assert val["trend_note"]
        keys = {d["key"] for d in val["drivers"]}
        assert {"base_value", "age_depreciation", "km_adjustment", "condition_adjustment"} <= keys
        assert val["market"]["source"] == "unavailable"
        assert val["market"]["note"]
        assert pack["readiness"]["score_label"] == "heuristic"
        assert pack["tco"]["forecast_label"] == "estimate"
        assert pack["tco"]["forecast"]["confidence_basis"] == "heuristic"
    finally:
        await world["client"].aclose()


@pytest.mark.asyncio
async def test_insights_pack_demo_sample_reachable_even_if_flagged_free():
    world = await _make_world(role="demo", free_account=True)
    try:
        resp = await world["client"].get(
            f"/api/v1/vehicles/{world['vehicle_id']}/insights-pack", headers=_auth(world)
        )
        assert resp.status_code == 200
        pack = resp.json()
        assert pack["sample"] is True
        assert pack["sample_marker"]
        assert pack["valuation"]["sample"] is True
        assert pack["valuation"]["source"] == "demo_sample"
        assert pack["valuation"]["estimated_value"] == 24500.0
        assert pack["valuation"]["trend_status"] == "sample"

        export = await world["client"].get(
            f"/api/v1/vehicles/{world['vehicle_id']}/insights-pack/export?format=pdf",
            headers=_auth(world),
        )
        assert export.status_code == 200
        text = "\n".join(page.extract_text() or "" for page in PdfReader(__import__("io").BytesIO(export.content)).pages)
        assert "SAMPLE DATA" in text
    finally:
        await world["client"].aclose()


@pytest.mark.asyncio
async def test_insights_pack_valuation_snapshot_drivers_unknown_keys_and_trend():
    world = await _make_world()
    try:
        today = date.today()
        async with SessionLocal() as db:
            db.add_all([
                ValuationSnapshot(
                    vehicle_id=world["vehicle_id"], estimated_value=20000.0,
                    low=18000.0, high=22000.0, currency="AUD",
                    factors=json.dumps({"base_value": 21000.0, "mystery_flag": 7}),
                    recommendations=json.dumps(["Keep servicing"]),
                    created_at=datetime.now(timezone.utc) - timedelta(days=30),
                ),
                ValuationSnapshot(
                    vehicle_id=world["vehicle_id"], estimated_value=22500.0,
                    low=20000.0, high=24500.0, currency="AUD",
                    factors=json.dumps({
                        "base_value": 23000.0,
                        "odometer_adjustment": -500.0,
                        "custom_driver": "unknown-value",
                    }),
                    recommendations=json.dumps(["Fix brakes"]),
                    created_at=datetime.now(timezone.utc),
                ),
                MarketListingCache(
                    make="toyota", model="corolla", year=2021, source="carsguide",
                    listings="[]", sample_size=12, fetched_at=datetime.now(timezone.utc),
                ),
            ])
            await db.commit()

        resp = await world["client"].get(
            f"/api/v1/vehicles/{world['vehicle_id']}/insights-pack", headers=_auth(world)
        )
        assert resp.status_code == 200
        val = resp.json()["valuation"]
        assert val["source"] == "valuation_snapshot"
        assert val["estimated_value"] == 22500.0
        assert val["recommendations"] == ["Fix brakes"]
        drivers = {d["key"]: d for d in val["drivers"]}
        assert drivers["base_value"]["label"] == "Base value"
        assert drivers["odometer_adjustment"]["label"] == "Odometer adjustment"
        assert drivers["custom_driver"]["value"] == "unknown-value"
        assert drivers["custom_driver"]["label"] == "Other valuation factor"
        assert val["trend"] == [
            {"date": str(today - timedelta(days=30)), "value": 20000.0},
            {"date": str(today), "value": 22500.0},
        ]
        assert val["trend_status"] == "available"
        assert val["market"]["source"] == "carsguide"
        assert val["market"]["sample_size"] == 12
        assert val["market"]["stale"] is False
    finally:
        await world["client"].aclose()


@pytest.mark.asyncio
async def test_insights_pack_tco_parity_with_analytics():
    world = await _make_world()
    try:
        await _add_rich_records(world["vehicle_id"])
        pack_resp = await world["client"].get(
            f"/api/v1/vehicles/{world['vehicle_id']}/insights-pack", headers=_auth(world)
        )
        analytics_resp = await world["client"].get(
            f"/api/v1/vehicles/{world['vehicle_id']}/analytics", headers=_auth(world)
        )
        assert pack_resp.status_code == 200
        assert analytics_resp.status_code == 200
        pack = pack_resp.json()
        analytics = analytics_resp.json()
        tco = pack["tco"]
        assert tco["summary"] == analytics["summary"]
        assert tco["monthly"] == analytics["monthly"]
        assert tco["insights"] == analytics["insights"]
        for key, value in analytics["forecast"].items():
            assert tco["forecast"][key] == value
        assert tco["forecast"]["confidence_basis"] == "heuristic"
        assert tco["forecast_label"] == "estimate"
    finally:
        await world["client"].aclose()


@pytest.mark.asyncio
async def test_insights_pack_export_pdf_and_privacy():
    world = await _make_world()
    try:
        await _add_rich_records(world["vehicle_id"])
        resp = await world["client"].get(
            f"/api/v1/vehicles/{world['vehicle_id']}/insights-pack/export?format=pdf",
            headers=_auth(world),
        )
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("application/pdf")
        expected_name = f"ownership-report-{world['vehicle_id']}-{date.today().isoformat()}.pdf"
        assert f'filename="{expected_name}"' in resp.headers["content-disposition"]
        assert resp.content.startswith(b"%PDF")
        assert len(resp.content) > 1000

        reader = PdfReader(__import__("io").BytesIO(resp.content))
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
        metadata = " ".join(str(v) for v in (reader.metadata or {}).values())
        for needle in ["Ownership Insights Pack", "Resale readiness", "Valuation",
                       "Total cost of ownership", "Disclaimer", "informational only",
                       "not a formal appraisal", SCHEMA_VERSION]:
            assert needle in text, needle
        combined = text + " " + metadata
        for private in [world["vin"], world["email"], world["display_name"], world["rego"]]:
            if private:
                assert private not in combined

        pack = (await world["client"].get(
            f"/api/v1/vehicles/{world['vehicle_id']}/insights-pack", headers=_auth(world)
        )).json()
        payload = json.dumps(pack)
        for private in [world["vin"], world["email"], world["display_name"], world["rego"]]:
            if private:
                assert private not in payload
    finally:
        await world["client"].aclose()


@pytest.mark.asyncio
async def test_insights_pack_demo_free_account_valuation_route_reaches_sample():
    world = await _make_world(role="demo", free_account=True)
    app.dependency_overrides[require_ai_rate_limit] = lambda: None
    try:
        resp = await world["client"].post(
            f"/api/v1/vehicles/{world['vehicle_id']}/valuation",
            headers=_auth(world),
            json={},
        )
        assert resp.status_code == 200
        assert resp.json()["model"] == "demo-sample"
    finally:
        app.dependency_overrides.pop(require_ai_rate_limit, None)
        await world["client"].aclose()
