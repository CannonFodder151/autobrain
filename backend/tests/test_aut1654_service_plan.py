"""AUT-400 Phase 0: explainable service-plan API contract and safety tests.

Requires Postgres (uses the shared test DATABASE_URL; init_db creates tables
for the test database). Covers OAuth, flag-off 404, schema/contract, fallback
coverage for every schedule type, diagnostic safety, and telemetry events.
"""

import os

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://autobrain:autobrain@localhost:5432/autobrain")
os.environ.setdefault("SECRET_KEY", "test-secret")

import uuid  # noqa: E402
from datetime import date, datetime, timezone  # noqa: E402

import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.core.security import create_access_token, hash_password  # noqa: E402
from app.db.session import SessionLocal, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.diagnostic import Diagnostic  # noqa: E402
from app.models.product_event import ProductEvent  # noqa: E402
from app.models.service import ServiceRecord  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.vehicle import Vehicle  # noqa: E402
from app.services import ai_client  # noqa: E402
from app.services.ai_fallbacks import (  # noqa: E402
    SERVICE_INTERVALS,
    predict_service_fallback,
)
from app.services.service_plan import (  # noqa: E402
    DIAGNOSTIC_SERVICE_TYPE,
    PLAN_SERVICE_TYPES,
)

FORBIDDEN_WORDS = ("de" + "lay", "safe to " + "ignore", "no " + "rush")

EXPECTED_INTERVALS = {
    "scheduled": (20000, 12),
    "tyre_rotation": (10000, 12),
    "air_filter": (30000, 24),
    "brake_fluid": (50000, 24),
    "coolant": (100000, 48),
    "transmission": (80000, 48),
    "spark_plugs": (60000, 48),
    "timing_belt": (100000, 60),
    "brake_pads": (40000, 36),
    "battery": (60000, 48),
}


@pytest_asyncio.fixture(scope="module", autouse=True, loop_scope="session")
async def _init_schema() -> None:
    await init_db()


async def _make_world(*, odometer_km: int = 42000) -> dict:
    suffix = uuid.uuid4().hex[:8]
    async with SessionLocal() as db:
        user = User(
            email=f"plan-{suffix}@example.com",
            display_name="Plan Owner",
            hashed_password=hash_password("hunter22"),
            max_vehicles=3,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        vehicle = Vehicle(
            user_id=user.id,
            nickname="Plan Test",
            make="Toyota",
            model="Corolla",
            year=2021,
            odometer_km=odometer_km,
            vin=f"TESTVIN{suffix}".upper(),
            rego=f"PLAN{suffix[:4]}".upper(),
            powertrain="ICE",
        )
        db.add(vehicle)
        await db.commit()
        await db.refresh(vehicle)
        token = create_access_token(user.id)
        vehicle_id = vehicle.id
        rego = vehicle.rego or ""
        vin = vehicle.vin or ""
    client = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    return {
        "client": client,
        "token": token,
        "vehicle_id": vehicle_id,
        "vin": vin,
        "rego": rego,
    }


def _stub_no_ai(monkeypatch) -> None:
    async def _none(_payload: dict) -> None:
        return None

    monkeypatch.setattr(ai_client, "predict_service", _none)


def _stub_workers(monkeypatch) -> None:
    import app.api.v1.services as services_mod
    import app.workers.tasks as tasks_mod

    monkeypatch.setattr(tasks_mod, "fire_and_forget", lambda *a, **k: None)
    monkeypatch.setattr(services_mod, "queue_embedding", lambda *a, **k: None)


def test_fallback_intervals_cover_all_schedule_types_without_oil_default() -> None:
    for service_type, (km, months) in EXPECTED_INTERVALS.items():
        assert service_type in SERVICE_INTERVALS
        out = predict_service_fallback(
            {
                "service_type": service_type,
                "odometer_km": 50000,
                "make": "",
                "service_history": [],
            }
        )
        assert out["interval_km"] == km, service_type
        assert out["interval_months"] == months, service_type
        assert out["next_due_km"] == ((50000 // km) + 1) * km, service_type
        assert out["model"] == "rule-based-fallback"


def test_fallback_is_request_derived_and_ignores_unsent_last_service_date() -> None:
    base = {
        "service_type": "scheduled",
        "odometer_km": 30000,
        "last_service_km": 10000,
        "last_service_days_ago": 100,
        "make": "",
        "service_history": [],
    }
    out = predict_service_fallback(base)
    assert out["due_in_km"] == 0
    assert out["next_due_km"] == 30000
    assert out["due_in_days"] == 12 * 30 - 100

    # An extra field the endpoint never sends must not change the answer.
    with_unsent = predict_service_fallback({**base, "last_service_date": "2000-01-01"})
    assert with_unsent == out


def test_fallback_normalizes_legacy_oil_to_scheduled() -> None:
    out = predict_service_fallback(
        {
            "service_type": "oil_change",
            "odometer_km": 40000,
            "last_service_km": 35000,
            "make": "Toyota",
            "service_history": [],
        }
    )
    assert out["service_type"] == "scheduled"
    assert out["interval_km"] == 18000
    assert out["next_due_km"] == 53000


def test_plan_source_has_no_forbidden_wording() -> None:
    from pathlib import Path

    source = Path(__file__).resolve().parent.parent / "app" / "services" / "service_plan.py"
    text = source.read_text().lower()
    for bad in FORBIDDEN_WORDS:
        assert bad not in text


@pytest.mark.asyncio
async def test_plan_requires_oauth(monkeypatch) -> None:
    world = await _make_world()
    try:
        monkeypatch.setattr(settings, "SERVICE_PLAN_ENABLED", True)
        resp = await world["client"].get(
            f"/api/v1/vehicles/{world['vehicle_id']}/service-plan"
        )
        assert resp.status_code == 401
    finally:
        await world["client"].aclose()


@pytest.mark.asyncio
async def test_plan_flag_off_returns_404(monkeypatch) -> None:
    world = await _make_world()
    try:
        monkeypatch.setattr(settings, "SERVICE_PLAN_ENABLED", False)
        headers = {"Authorization": f"Bearer {world['token']}"}
        resp = await world["client"].get(
            f"/api/v1/vehicles/{world['vehicle_id']}/service-plan",
            headers=headers,
        )
        assert resp.status_code == 404
    finally:
        await world["client"].aclose()


@pytest.mark.asyncio
async def test_plan_contract_and_all_schedule_types(monkeypatch) -> None:
    world = await _make_world(odometer_km=42000)
    try:
        monkeypatch.setattr(settings, "SERVICE_PLAN_ENABLED", True)
        _stub_no_ai(monkeypatch)
        headers = {"Authorization": f"Bearer {world['token']}"}
        resp = await world["client"].get(
            f"/api/v1/vehicles/{world['vehicle_id']}/service-plan",
            headers=headers,
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["vehicle_id"] == world["vehicle_id"]
        assert body["plan_version"] == 1
        assert body["odometer_km"] == 42000
        generated = datetime.fromisoformat(body["generated_at"])
        assert generated.tzinfo is not None
        assert abs((datetime.now(timezone.utc) - generated).total_seconds()) < 120

        suggestions = body["suggestions"]
        by_type = {s["service_type"]: s for s in suggestions}
        for service_type in PLAN_SERVICE_TYPES:
            assert service_type in by_type, service_type
        assert DIAGNOSTIC_SERVICE_TYPE not in by_type

        allowed_signals = {
            "mileage",
            "time",
            "service_history",
            "make_interval",
            "diagnostic",
        }
        for s in suggestions:
            assert s["priority"] in ("normal", "safety")
            assert s["source"] in ("ai", "rule_fallback")
            assert s["confidence_basis"] == "heuristic"
            assert 0.0 <= s["confidence"] <= 1.0
            assert isinstance(s["rationale"], str) and s["rationale"]
            assert isinstance(s["next_due_km"], int)
            assert date.fromisoformat(s["next_due_date"])
            assert s["due_in_km"] >= 0 and s["due_in_days"] >= 0
            assert isinstance(s["basis"], list) and len(s["basis"]) >= 1
            for item in s["basis"]:
                assert item["signal"] in allowed_signals
                assert item["explanation"] and "value" in item
            text = (s["rationale"] + " " + " ".join(
                b["explanation"] for b in s["basis"]
            )).lower()
            for bad in FORBIDDEN_WORDS:
                assert bad not in text

        scheduled = by_type["scheduled"]
        assert scheduled["source"] == "rule_fallback"
        assert scheduled["priority"] == "normal"
        signals = {b["signal"] for b in scheduled["basis"]}
        assert {"mileage", "time", "service_history", "make_interval"} <= signals
        # Toyota make multiplier: 20,000 km * 0.9 = 18,000 km; next interval after 42,000 is 54,000.
        assert scheduled["next_due_km"] == 54000
    finally:
        await world["client"].aclose()


@pytest.mark.asyncio
async def test_plan_uses_ai_result_for_numbers_and_marks_source_ai(monkeypatch) -> None:
    world = await _make_world(odometer_km=42000)
    try:
        monkeypatch.setattr(settings, "SERVICE_PLAN_ENABLED", True)

        async def _fake_ai(payload: dict) -> dict:
            return {
                "service_type": payload["service_type"],
                "next_due_km": 65432,
                "next_due_date": "2030-01-02",
                "due_in_km": 23432,
                "due_in_days": 500,
                "confidence": 0.77,
                "reason": "AI prose that must not override structured basis",
            }

        monkeypatch.setattr(ai_client, "predict_service", _fake_ai)
        headers = {"Authorization": f"Bearer {world['token']}"}
        resp = await world["client"].get(
            f"/api/v1/vehicles/{world['vehicle_id']}/service-plan",
            headers=headers,
        )
        assert resp.status_code == 200, resp.text
        suggestions = resp.json()["suggestions"]
        s = next(x for x in suggestions if x["service_type"] == "scheduled")
        assert s["source"] == "ai"
        assert s["next_due_km"] == 65432
        assert s["next_due_date"] == "2030-01-02"
        assert s["confidence"] == 0.77
        assert s["confidence_basis"] == "heuristic"
        assert "AI prose" not in s["rationale"]
    finally:
        await world["client"].aclose()


@pytest.mark.asyncio
async def test_high_and_critical_diagnostics_produce_safety_inspection_suggestions(
    monkeypatch,
) -> None:
    world = await _make_world(odometer_km=50000)
    try:
        async with SessionLocal() as db:
            diag_high = Diagnostic(
                vehicle_id=world["vehicle_id"],
                symptoms="brake grinding noise",
                ai_response="{}",
                summary="Brake inspection needed",
                severity="high",
                status="open",
            )
            diag_critical = Diagnostic(
                vehicle_id=world["vehicle_id"],
                symptoms="overheating",
                ai_response="{}",
                summary="Critical overheating",
                severity="critical",
                status="open",
            )
            db.add_all([diag_high, diag_critical])
            await db.commit()
            await db.refresh(diag_high)
            await db.refresh(diag_critical)
            high_id, critical_id = diag_high.id, diag_critical.id

        monkeypatch.setattr(settings, "SERVICE_PLAN_ENABLED", True)
        _stub_no_ai(monkeypatch)
        headers = {"Authorization": f"Bearer {world['token']}"}
        resp = await world["client"].get(
            f"/api/v1/vehicles/{world['vehicle_id']}/service-plan",
            headers=headers,
        )
        assert resp.status_code == 200, resp.text
        suggestions = resp.json()["suggestions"]
        safety = [
            s for s in suggestions
            if s["service_type"] == DIAGNOSTIC_SERVICE_TYPE
        ]
        assert len(safety) == 2
        refs = {ref["id"]: ref["severity"] for s in safety for ref in s["diagnostic_refs"]}
        assert refs == {high_id: "high", critical_id: "critical"}
        for s in safety:
            assert s["priority"] == "safety"
            assert "inspection" in s["rationale"].lower()
            assert "repair" in s["rationale"].lower()
            assert "inspection" in s["rationale"].lower()
            assert any(b["signal"] == "diagnostic" for b in s["basis"])
            text = (s["rationale"] + " " + " ".join(
                b["explanation"] for b in s["basis"]
            )).lower()
            for bad in FORBIDDEN_WORDS:
                assert bad not in text
    finally:
        await world["client"].aclose()


@pytest.mark.asyncio
async def test_low_medium_diagnostics_do_not_suppress_or_defer_due_items(
    monkeypatch,
) -> None:
    world = await _make_world(odometer_km=50000)
    try:
        async with SessionLocal() as db:
            db.add_all([
                Diagnostic(
                    vehicle_id=world["vehicle_id"],
                    symptoms="faint hum",
                    ai_response="{}",
                    severity="low",
                    status="open",
                ),
                Diagnostic(
                    vehicle_id=world["vehicle_id"],
                    symptoms="slow start",
                    ai_response="{}",
                    severity="medium",
                    status="open",
                ),
                Diagnostic(
                    vehicle_id=world["vehicle_id"],
                    symptoms="resolved old issue",
                    ai_response="{}",
                    severity="critical",
                    status="resolved",
                ),
            ])
            await db.commit()

        monkeypatch.setattr(settings, "SERVICE_PLAN_ENABLED", True)
        _stub_no_ai(monkeypatch)
        headers = {"Authorization": f"Bearer {world['token']}"}
        resp = await world["client"].get(
            f"/api/v1/vehicles/{world['vehicle_id']}/service-plan",
            headers=headers,
        )
        assert resp.status_code == 200, resp.text
        suggestions = resp.json()["suggestions"]
        by_type = {s["service_type"]: s for s in suggestions}
        for service_type in PLAN_SERVICE_TYPES:
            item = by_type[service_type]
            assert item["priority"] == "normal"
            assert item["due_in_km"] >= 0
            assert item["due_in_days"] >= 0
        diag_items = [
            s for s in suggestions
            if s["service_type"] == DIAGNOSTIC_SERVICE_TYPE
        ]
        assert len(diag_items) == 2
        assert all(s["priority"] == "normal" for s in diag_items)
        assert all("inspection" in s["rationale"].lower() for s in diag_items)
    finally:
        await world["client"].aclose()


@pytest.mark.asyncio
async def test_telemetry_events_recorded_without_pii(monkeypatch) -> None:
    world = await _make_world(odometer_km=42000)
    try:
        monkeypatch.setattr(settings, "SERVICE_PLAN_ENABLED", True)
        _stub_no_ai(monkeypatch)
        _stub_workers(monkeypatch)
        headers = {"Authorization": f"Bearer {world['token']}"}
        vid = world["vehicle_id"]

        view = await world["client"].get(
            f"/api/v1/vehicles/{vid}/service-plan", headers=headers
        )
        assert view.status_code == 200, view.text

        created = await world["client"].post(
            f"/api/v1/vehicles/{vid}/services",
            headers=headers,
            json={
                "service_date": date.today().isoformat(),
                "odometer_km": 42000,
                "service_type": "brake_pads",
                "status": "scheduled",
                "description": "from plan suggestion",
            },
        )
        assert created.status_code == 201, created.text
        service_id = created.json()["id"]

        deleted = await world["client"].delete(
            f"/api/v1/vehicles/{vid}/services/{service_id}", headers=headers
        )
        assert deleted.status_code == 204, deleted.text

        async with SessionLocal() as db:
            rows = list(
                (await db.scalars(
                    select(ProductEvent).where(ProductEvent.vehicle_id == vid)
                )).all()
            )
        by_event = {row.event_name: row for row in rows}
        assert {"service_plan_viewed", "service_suggestion_scheduled",
                "service_suggestion_unscheduled"} <= set(by_event)

        scheduled = by_event["service_suggestion_scheduled"]
        assert scheduled.service_type == "brake_pads"
        assert scheduled.source == "rule_fallback"
        assert scheduled.priority == "normal"

        unscheduled = by_event["service_suggestion_unscheduled"]
        assert unscheduled.service_type == "brake_pads"
        assert unscheduled.source == "rule_fallback"
        assert unscheduled.priority == "normal"

        for row in rows:
            values = " ".join(
                str(v) for v in (
                    row.event_name,
                    row.vehicle_id,
                    row.service_type,
                    row.source,
                    row.priority,
                )
            )
            assert world["vin"] not in values
            assert world["rego"] not in values
    finally:
        await world["client"].aclose()
