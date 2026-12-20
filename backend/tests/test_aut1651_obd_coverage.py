"""AUT-401 Phase 0: coverage-aware diagnostics API, reason codes, telemetry."""

import hashlib
import json
import uuid

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.security import create_access_token
from app.db.session import Base, get_db
from app.main import app
from app.models.obd import ObdCoverageEvent
from app.models.user import User
from app.models.vehicle import Vehicle
from app.services import obd_coverage
from app.services.obd_coverage import (
    REASON_CODES,
    REASON_MESSAGES,
    compute_coverage,
    telemetry_payload,
    vehicle_hash,
    vehicles_covered,
)
from app.services.obd_dtc import (
    MANUFACTURER_DTC_DESCRIPTIONS,
    describe_dtc,
    describe_dtc_with_source,
    enrich_codes,
    enrich_codes_with_provenance,
)
from app.services.rate_limit import require_ai_rate_limit

engine = create_async_engine(
    "sqlite+aiosqlite://",
    poolclass=StaticPool,
    connect_args={"check_same_thread": False},
)
SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


@pytest_asyncio.fixture(scope="module", autouse=True, loop_scope="session")
async def _schema():
    from app import models as _models  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async def _local_db():
        async with SessionLocal() as session:
            yield session

    app.dependency_overrides[get_db] = _local_db
    app.dependency_overrides[require_ai_rate_limit] = lambda: None
    yield
    app.dependency_overrides.pop(get_db, None)
    app.dependency_overrides.pop(require_ai_rate_limit, None)


async def _make_world(
    *, make: str = "Toyota", model: str = "Corolla", year: int = 2020,
    vin: str = "JTDBR32E900123456",
) -> dict:
    suffix = uuid.uuid4().hex[:8]
    async with SessionLocal() as db:
        user = User(
            email=f"cov-{suffix}@example.com",
            display_name="Coverage Tester",
            hashed_password="x",
            role="user",
            max_vehicles=3,
            obd_enabled=True,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        vehicle = Vehicle(
            user_id=user.id, nickname="Whip", odometer_km=1000,
            make=make, model=model, year=year, vin=vin,
        )
        db.add(vehicle)
        await db.commit()
        await db.refresh(vehicle)
        user_id, vehicle_id = user.id, vehicle.id
    return {
        "token": create_access_token(user_id),
        "vehicle_id": vehicle_id,
        "base": f"/api/v1/vehicles/{vehicle_id}/obd",
    }


def _client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


class _V:
    def __init__(self, make="Toyota", model="Corolla", year=2020, vin=None):
        self.make = make
        self.model = model
        self.year = year
        self.vin = vin


def test_tier_mapping_and_all_unsupported_reason_codes(monkeypatch) -> None:
    v = _V()
    assert compute_coverage(v) == {"tier": "generic", "coverageVersion": obd_coverage.COVERAGE_VERSION}
    out = compute_coverage(
        v, enhanced_requested=True, enabled=False, description_source="generic_dictionary"
    )
    assert out["tier"] == "limited"
    assert out["reasonCode"] == "license_unavailable"
    assert out["descriptionSource"] == "generic_dictionary"
    assert out["reasonMessage"]

    assert compute_coverage(v, enhanced_requested=True, adapter_supported=False)["reasonCode"] == "adapter_unsupported"
    assert compute_coverage(v, enhanced_requested=True, firmware_supported=False)["reasonCode"] == "firmware_unsupported"
    assert compute_coverage(v, enhanced_requested=True, runtime_reason="module_no_response")["reasonCode"] == "module_no_response"
    assert compute_coverage(v, enhanced_requested=True, runtime_reason="timeout")["reasonCode"] == "timeout"

    assert compute_coverage(v, enhanced_requested=True, enabled=True)["reasonCode"] == "make_not_covered"

    registry = {
        "coverageVersion": "coverage-v1",
        "rows": [
            {"key": "toyota|corolla|2020", "make": "toyota", "model": "corolla", "year": "2020",
             "tier": "enhanced", "enhanced": "verified", "status": "verified"},
            {"key": "mazda|3|2021", "make": "mazda", "model": "3", "year": "2021",
             "tier": "enhanced", "enhanced": "pending", "status": "pending"},
        ],
    }
    ok = compute_coverage(v, enhanced_requested=True, enabled=True, registry=registry)
    assert ok["tier"] == "enhanced" and ok["coverageVersion"] == obd_coverage.COVERAGE_VERSION
    # Normal (not explicitly enhanced) responses reflect verified registry when flag is on,
    # and fall back to the honest generic badge when the flag is off.
    assert compute_coverage(v, enabled=True, registry=registry)["tier"] == "enhanced"
    assert compute_coverage(v, enabled=False, registry=registry)["tier"] == "generic"
    assert compute_coverage(v, enabled=True, registry=registry)["coverageVersion"] == obd_coverage.COVERAGE_VERSION
    assert compute_coverage(
        _V(make="Honda"), enhanced_requested=True, enabled=True, registry=registry
    )["reasonCode"] == "make_not_covered"
    assert compute_coverage(
        _V(year=2019), enhanced_requested=True, enabled=True, registry=registry
    )["reasonCode"] == "model_year_not_covered"
    assert compute_coverage(
        _V(make="Mazda", model="3", year=2021), enhanced_requested=True, enabled=True, registry=registry
    )["reasonCode"] == "license_unavailable"

    seen = {
        "adapter_unsupported", "firmware_unsupported", "make_not_covered",
        "model_year_not_covered", "license_unavailable", "module_no_response", "timeout",
    }
    assert set(REASON_CODES) == seen
    assert obd_coverage.COVERAGE_VERSION == "coverage-v1"
    assert all(REASON_MESSAGES[r] for r in REASON_CODES)
    assert vehicles_covered(registry) == 1
    assert vehicles_covered() == 0
    assert compute_coverage(v, enhanced_requested=True, enabled=True, registry=registry, description_source="manufacturer")["descriptionSource"] == "manufacturer"
    with pytest.raises(ValueError):
        compute_coverage(v, enhanced_requested=True, runtime_reason="not_a_reason")


def test_description_provenance_labels(monkeypatch) -> None:
    assert describe_dtc("p0301") == "Cylinder 1 misfire detected"
    assert describe_dtc_with_source("P0301") == ("Cylinder 1 misfire detected", "generic_dictionary")
    desc, source = describe_dtc_with_source("p0999")
    assert source == "generic_pattern_fallback"
    assert desc == "Generic powertrain diagnostic trouble code P0999"
    assert describe_dtc_with_source("nope")[1] == "generic_pattern_fallback"

    assert enrich_codes(["p0301"]) == [{"code": "P0301", "description": "Cylinder 1 misfire detected"}]
    enriched = enrich_codes_with_provenance(["p0301", "p0999"])
    assert [x["descriptionSource"] for x in enriched] == [
        "generic_dictionary", "generic_pattern_fallback",
    ]

    monkeypatch.setitem(MANUFACTURER_DTC_DESCRIPTIONS, "P0301", "OEM cylinder 1 misfire")
    assert describe_dtc_with_source("P0301") == ("OEM cylinder 1 misfire", "manufacturer")


@pytest.mark.asyncio
async def test_api_coverage_matrix_flag_off_and_unsupported_paths(monkeypatch) -> None:
    monkeypatch.setattr(settings, "ENHANCED_COVERAGE_ENABLED", False)
    world = await _make_world()
    headers = {"Authorization": f"Bearer {world['token']}"}
    base = world["base"]

    async with _client() as client:
        matrix = await client.get("/api/v1/coverage/matrix", headers=headers)
        assert matrix.status_code == 200, matrix.text
        m = matrix.json()
        assert m["coverageVersion"] == "coverage-v1"
        assert m["enhancedCoverage"] == "none"
        assert m["rows"][0]["tier"] == "generic"
        assert set(m["reasonCodes"]) == set(REASON_CODES)

        generic = await client.get(f"{base}/coverage", headers=headers)
        assert generic.status_code == 200, generic.text
        assert generic.json()["tier"] == "generic"
        assert generic.json()["coverageVersion"] == obd_coverage.COVERAGE_VERSION

        enhanced = await client.get(f"{base}/coverage?requested=enhanced", headers=headers)
        assert enhanced.status_code == 200
        body = enhanced.json()
        assert body["tier"] == "limited"
        assert body["reasonCode"] == "license_unavailable"
        assert body["reasonMessage"]

        for query, reason in (
            ("requested=enhanced&adapter_supported=false", "adapter_unsupported"),
            ("requested=enhanced&firmware_supported=false", "firmware_unsupported"),
            ("requested=enhanced&runtime_reason=module_no_response", "module_no_response"),
            ("requested=enhanced&runtime_reason=timeout", "timeout"),
        ):
            r = await client.get(f"{base}/coverage?{query}", headers=headers)
            assert r.status_code == 200, r.text
            assert r.json()["tier"] == "limited"
            assert r.json()["reasonCode"] == reason

        monkeypatch.setattr(settings, "ENHANCED_COVERAGE_ENABLED", True)
        r = await client.get(f"{base}/coverage?requested=enhanced", headers=headers)
        assert r.status_code == 200
        assert r.json()["reasonCode"] == "make_not_covered"

        registry = {
            "coverageVersion": "coverage-v1",
            "rows": [{"key": "toyota|corolla|2020", "make": "toyota", "model": "corolla",
                      "year": "2020", "tier": "enhanced", "enhanced": "verified",
                      "status": "verified"}],
        }
        monkeypatch.setattr(obd_coverage, "get_coverage_matrix", lambda: registry)
        r = await client.get(f"{base}/coverage?requested=enhanced", headers=headers)
        assert r.status_code == 200
        assert r.json()["tier"] == "enhanced"

        other = await _make_world(year=2018)
        r = await client.get(
            f"{other['base']}/coverage?requested=enhanced",
            headers={"Authorization": f"Bearer {other['token']}"},
        )
        assert r.status_code == 200
        assert r.json()["reasonCode"] == "model_year_not_covered"

        monkeypatch.setattr(settings, "ENHANCED_COVERAGE_ENABLED", False)
        monkeypatch.setattr(obd_coverage, "get_coverage_matrix", lambda: obd_coverage._PUBLISHED)

        settings_resp = await client.get(f"{base}/settings", headers=headers)
        assert settings_resp.status_code == 200, settings_resp.text
        assert settings_resp.json()["coverage"]["tier"] == "generic"
        assert settings_resp.json()["coverage"]["coverageVersion"] == "coverage-v1"

        started = await client.post(f"{base}/sessions", headers=headers)
        assert started.status_code == 201, started.text
        assert started.json()["coverage"]["tier"] == "generic"
        assert started.json()["coverage"]["coverageVersion"] == obd_coverage.COVERAGE_VERSION
        sid = started.json()["id"]

        detail = await client.get(f"{base}/sessions/{sid}", headers=headers)
        assert detail.status_code == 200
        assert detail.json()["coverage"]["tier"] == "generic"
        listed = await client.get(f"{base}/sessions", headers=headers)
        assert listed.status_code == 200
        assert listed.json()[0]["coverage"]["tier"] == "generic"
        stopped = await client.post(f"{base}/sessions/{sid}/stop", headers=headers)
        assert stopped.status_code == 200
        assert stopped.json()["coverage"]["tier"] == "generic"

        read = await client.post(
            f"{base}/codes/read",
            headers=headers,
            json={"codes": ["P0301", "P0999"]},
        )
        assert read.status_code == 200, read.text
        assert [row["descriptionSource"] for row in read.json()] == [
            "generic_dictionary", "generic_pattern_fallback",
        ]
        assert read.json()[0]["description"] == "Cylinder 1 misfire detected"
        assert read.json()[0]["coverage"]["tier"] == "generic"
        assert read.json()[0]["coverage"]["coverageVersion"] == "coverage-v1"
        codes = await client.get(f"{base}/codes", headers=headers)
        assert codes.status_code == 200, codes.text
        assert codes.json()[0]["coverage"]["coverageVersion"] == "coverage-v1"


@pytest.mark.asyncio
async def test_diagnostics_enhanced_request_and_telemetry_privacy(monkeypatch) -> None:
    monkeypatch.setattr(settings, "ENHANCED_COVERAGE_ENABLED", False)

    async def fake_run(payload: dict) -> dict:
        return {
            "summary": "Generic result",
            "severity": "low",
            "estimated_cost": 100.0,
            "items": [],
            "parts_needed": [],
            "recommended_actions": [],
            "model": "fake",
        }

    monkeypatch.setattr("app.api.v1.diagnostics.run_diagnostics", fake_run)
    monkeypatch.setattr("app.api.v1.diagnostics.queue_embedding", lambda *a, **k: None)

    vin = "JM1BL1S50A1234567"
    world = await _make_world(make="Mazda", model="3", year=2021, vin=vin)
    headers = {"Authorization": f"Bearer {world['token']}"}
    base = world["base"]

    payload = telemetry_payload("enhanced_request", _V(vin=vin), {"tier": "limited", "coverageVersion": "1.0"})
    assert "vin" not in payload
    assert vin not in json.dumps(payload)
    assert payload["vehicle_hash"] == hashlib.sha256(f"{settings.SECRET_KEY}:{vin}".encode()).hexdigest()
    assert payload["vehicle_hash"] != vin

    async with _client() as client:
        started = await client.post(f"{base}/sessions", headers=headers)
        assert started.status_code == 201, started.text
        sid = started.json()["id"]
        stopped = await client.post(f"{base}/sessions/{sid}/stop", headers=headers)
        assert stopped.status_code == 200

        diag = await client.post(
            f"/api/v1/vehicles/{world['vehicle_id']}/diagnostics",
            headers=headers,
            json={
                "symptoms": "rough idle and shaking",
                "obd_codes": ["p0301"],
                "requested_coverage": "enhanced",
            },
        )
        assert diag.status_code == 200, diag.text
        cov = diag.json()["coverage"]
        assert cov["tier"] == "limited"
        assert cov["reasonCode"] == "license_unavailable"
        assert cov["reasonMessage"]

        metrics = await client.get("/api/v1/obd/coverage/metrics", headers=headers)
        assert metrics.status_code == 200, metrics.text
        m = metrics.json()
        assert set(m) == {
            "coverageVersion", "pctSessionsWithEnhancedData",
            "unsupportedRequestRate", "vehiclesCovered",
        }
        assert m["coverageVersion"] == "coverage-v1"
        assert m["pctSessionsWithEnhancedData"] == 0.0
        assert m["vehiclesCovered"] == 0

    expected_hash = vehicle_hash(vin)
    async with SessionLocal() as db:
        rows = list(
            (await db.scalars(
                select(ObdCoverageEvent).where(ObdCoverageEvent.vehicle_hash == expected_hash)
            )).all()
        )
        assert {r.event for r in rows} >= {
            "session_started", "session_completed", "enhanced_request",
            "unsupported_enhanced_request", "tier_shown",
        }
        for row in rows:
            assert row.vehicle_make == "Mazda"
            assert row.vehicle_model == "3"
            assert row.vehicle_year == 2021
            assert row.vehicle_hash == expected_hash
            values = [str(getattr(row, col)) for col in (
                "event", "tier", "reason_code", "description_source", "coverage_version",
                "vehicle_make", "vehicle_model", "vehicle_year", "vehicle_hash", "session_id",
            )]
            assert all(vin not in value for value in values)
