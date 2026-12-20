"""AUT-1568: OBD-II live session, snapshots, DTC enrichment and export API.

Runs on isolated SQLite (no Postgres/Redis):
    pytest backend/tests/test_aut1568_obd_live.py
"""

import uuid

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token
from app.db.session import Base, get_db
from app.main import app
from app.models.user import User
from app.models.vehicle import Vehicle
from app.services.obd_dtc import describe_dtc, enrich_codes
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


async def _make_world(*, obd_enabled: bool = True, role: str = "user") -> dict:
    suffix = uuid.uuid4().hex[:8]
    async with SessionLocal() as db:
        user = User(
            email=f"obd-{suffix}@example.com",
            display_name="OBD Tester",
            hashed_password="x",
            role=role,
            max_vehicles=3,
            obd_enabled=obd_enabled,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        vehicle = Vehicle(user_id=user.id, nickname="Whip", odometer_km=1000)
        db.add(vehicle)
        await db.commit()
        await db.refresh(vehicle)
        user_id, vehicle_id = user.id, vehicle.id
    return {
        "token": create_access_token(user_id),
        "user_id": user_id,
        "vehicle_id": vehicle_id,
        "base": f"/api/v1/vehicles/{vehicle_id}/obd",
    }


def _client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _start_session(client: AsyncClient, world: dict) -> str:
    headers = {"Authorization": f"Bearer {world['token']}"}
    r = await client.post(f"{world['base']}/sessions", headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_dtc_service_map_and_fallbacks() -> None:
    assert describe_dtc("p0301") == "Cylinder 1 misfire detected"
    assert describe_dtc("P0305") == "Cylinder 5 misfire detected"
    assert describe_dtc("p0999") == "Generic powertrain diagnostic trouble code P0999"
    assert "ignition" in describe_dtc("P0312").lower()
    assert "injector" in describe_dtc("P0201").lower()
    assert "emission" in describe_dtc("P0499").lower()
    assert "auxiliary input" in describe_dtc("P0599").lower()
    assert "output circuit" in describe_dtc("P0699").lower()
    assert "transmission" in describe_dtc("P0799").lower()
    assert "hybrid" in describe_dtc("P0A99").lower()
    assert "fuel and air" in describe_dtc("P0199").lower()
    assert "chassis" in describe_dtc("C1999").lower()
    assert "body" in describe_dtc("B1999").lower()
    assert "network" in describe_dtc("U1999").lower()
    assert "unrecognized" in describe_dtc("nope").lower()
    enriched = enrich_codes(["p0301", "P0301", "p0420", ""])
    assert [x["code"] for x in enriched] == ["P0301", "P0420"]
    assert enriched[0]["description"] == "Cylinder 1 misfire detected"


@pytest.mark.asyncio
async def test_session_requires_auth_obd_and_ownership() -> None:
    world = await _make_world()
    async with _client() as client:
        r = await client.post(f"{world['base']}/sessions")
        assert r.status_code == 401, r.text

        disabled = await _make_world(obd_enabled=False)
        headers = {"Authorization": f"Bearer {disabled['token']}"}
        r = await client.post(f"{disabled['base']}/sessions", headers=headers)
        assert r.status_code == 403, r.text

        demo = await _make_world(role="demo")
        r = await client.post(
            f"{demo['base']}/sessions",
            headers={"Authorization": f"Bearer {demo['token']}"},
        )
        assert r.status_code == 403, r.text

        other = await _make_world()
        r = await client.get(
            f"{world['base']}/sessions",
            headers={"Authorization": f"Bearer {other['token']}"},
        )
        assert r.status_code == 404, r.text


@pytest.mark.asyncio
async def test_live_session_ingest_list_stop_and_export() -> None:
    world = await _make_world()
    headers = {"Authorization": f"Bearer {world['token']}"}
    base = world["base"]
    async with _client() as client:
        session_id = await _start_session(client, world)

        r = await client.post(
            f"{base}/sessions/{session_id}/samples",
            headers=headers,
            json={"samples": [
                {
                    "captured_at": "2026-12-20T10:00:00Z",
                    "rpm": 1500, "speed": 42.5, "coolant": 88.0, "load": 31.5,
                    "maf": 12.4, "throttle": 18.0, "iat": 24.0,
                    "lat": -33.8688, "lng": 151.2093,
                },
                {
                    "captured_at": "2026-12-20T10:00:01Z",
                    "rpm": 2100, "speed": 51.0, "coolant": 89.0,
                },
            ]},
        )
        assert r.status_code == 201, r.text
        samples = r.json()
        assert len(samples) == 2
        assert samples[0]["rpm"] == 1500
        assert samples[1]["session_id"] == session_id

        listed = await client.get(f"{base}/sessions/{session_id}/samples", headers=headers)
        assert listed.status_code == 200
        assert [s["rpm"] for s in listed.json()] == [1500, 2100]

        sessions = await client.get(f"{base}/sessions", headers=headers)
        assert sessions.status_code == 200
        assert sessions.json()[0]["id"] == session_id

        detail = await client.get(f"{base}/sessions/{session_id}", headers=headers)
        assert detail.status_code == 200
        assert detail.json()["status"] == "active"

        csv_resp = await client.get(f"{base}/sessions/{session_id}/export", headers=headers)
        assert csv_resp.status_code == 200
        assert csv_resp.headers["content-type"].startswith("text/csv")
        assert "attachment; filename=" in csv_resp.headers["content-disposition"]
        assert "Captured At" in csv_resp.text
        assert "1500" in csv_resp.text and "151.2093" in csv_resp.text

        kml_resp = await client.get(
            f"{base}/sessions/{session_id}/export?fmt=kml", headers=headers
        )
        assert kml_resp.status_code == 200
        assert "application/vnd.google-earth.kml+xml" in kml_resp.headers["content-type"]
        assert kml_resp.text.count("<Placemark>") == 1
        assert "<coordinates>151.2093,-33.8688,0</coordinates>" in kml_resp.text
        assert "RPM: 1500.0" in kml_resp.text

        bad_fmt = await client.get(
            f"{base}/sessions/{session_id}/export?fmt=pdf", headers=headers
        )
        assert bad_fmt.status_code == 422

        stopped = await client.post(f"{base}/sessions/{session_id}/stop", headers=headers)
        assert stopped.status_code == 200
        assert stopped.json()["status"] == "stopped"
        assert stopped.json()["ended_at"] is not None

        again = await client.post(f"{base}/sessions/{session_id}/stop", headers=headers)
        assert again.status_code == 200

        rejected = await client.post(
            f"{base}/sessions/{session_id}/samples",
            headers=headers,
            json={"samples": [{"rpm": 900}]},
        )
        assert rejected.status_code == 409, rejected.text

        missing = await client.get(f"{base}/sessions/not-a-session", headers=headers)
        assert missing.status_code == 404


@pytest.mark.asyncio
async def test_disabled_user_gets_403_on_obd_reads_and_export() -> None:
    world = await _make_world()
    headers = {"Authorization": f"Bearer {world['token']}"}
    base = world["base"]
    async with _client() as client:
        session_id = await _start_session(client, world)
        r = await client.post(
            f"{base}/sessions/{session_id}/samples",
            headers=headers,
            json={"samples": [{"rpm": 1200, "lat": -33.8688, "lng": 151.2093}]},
        )
        assert r.status_code == 201, r.text
        for path, body in (
            ("/freeze-frames", {"dtc": "p0301", "rpm": 1000}),
            ("/readiness", {"mil": False, "dtc_count": 0, "ready": True, "monitors": {}}),
            ("/mode6", [{"mid": 1, "tid": 1, "value": 2}]),
        ):
            r = await client.post(f"{base}{path}", headers=headers, json=body)
            assert r.status_code == 201, r.text

        async with SessionLocal() as db:
            user = await db.get(User, world["user_id"])
            user.obd_enabled = False
            await db.commit()

        for path in (
            "/sessions",
            f"/sessions/{session_id}",
            f"/sessions/{session_id}/samples",
            f"/sessions/{session_id}/export",
            f"/sessions/{session_id}/export?fmt=kml",
            "/freeze-frames",
            "/readiness",
            "/mode6",
        ):
            r = await client.get(f"{base}{path}", headers=headers)
            assert r.status_code == 403, f"{path}: {r.status_code} {r.text}"


@pytest.mark.asyncio
async def test_freeze_frame_readiness_and_mode6_snapshots() -> None:
    world = await _make_world()
    headers = {"Authorization": f"Bearer {world['token']}"}
    base = world["base"]
    async with _client() as client:
        ff = await client.post(
            f"{base}/freeze-frames",
            headers=headers,
            json={
                "dtc": "p0301", "rpm": 1800, "speed": 35, "coolant": 90,
                "load": 44, "maf": 14.2, "throttle": 22, "iat": 25,
                "captured_at": "2026-12-20T10:05:00Z",
            },
        )
        assert ff.status_code == 201, ff.text
        assert ff.json()["dtc"] == "P0301"
        assert ff.json()["rpm"] == 1800
        frames = await client.get(f"{base}/freeze-frames", headers=headers)
        assert frames.status_code == 200
        assert len(frames.json()) == 1
        assert frames.json()[0]["id"] == ff.json()["id"]

        readiness = await client.post(
            f"{base}/readiness",
            headers=headers,
            json={
                "mil": True, "dtc_count": 2, "ready": False,
                "monitors": {"misfire": "ready", "catalyst": "not_ready"},
                "captured_at": "2026-12-20T10:06:00Z",
            },
        )
        assert readiness.status_code == 201, readiness.text
        assert readiness.json()["mil"] is True
        assert readiness.json()["monitors"]["catalyst"] == "not_ready"
        ready_list = await client.get(f"{base}/readiness", headers=headers)
        assert ready_list.status_code == 200
        assert ready_list.json()[0]["dtc_count"] == 2

        mode6 = await client.post(
            f"{base}/mode6",
            headers=headers,
            json=[
                {"mid": "0x01", "tid": 12, "value": 3.5, "raw": "0x0003"},
                {"mid": 2, "tid": "0x0D", "value": None, "raw": 7},
            ],
        )
        assert mode6.status_code == 201, mode6.text
        assert len(mode6.json()) == 2
        assert mode6.json()[0]["mid"] == "0x01"
        assert mode6.json()[0]["raw"] == "0x0003"
        assert mode6.json()[1]["tid"] == "0x0D"
        assert mode6.json()[1]["raw"] == "7"
        m6_list = await client.get(f"{base}/mode6", headers=headers)
        assert m6_list.status_code == 200
        assert len(m6_list.json()) == 2

        empty = await client.post(f"{base}/mode6", headers=headers, json=[])
        assert empty.status_code == 422


@pytest.mark.asyncio
async def test_dtc_read_clear_and_add_enrichment() -> None:
    world = await _make_world()
    headers = {"Authorization": f"Bearer {world['token']}"}
    base = world["base"]
    async with _client() as client:
        added = await client.post(
            f"{base}/codes", headers=headers, json={"code": "p0420"}
        )
        assert added.status_code == 201, added.text
        assert added.json()["description"] == "Catalyst system efficiency below threshold (bank 1)"

        read = await client.post(
            f"{base}/codes/read",
            headers=headers,
            json={"codes": ["P0301", "p0420", "P0301", "P0999"]},
        )
        assert read.status_code == 200, read.text
        rows = read.json()
        assert [r["code"] for r in rows] == ["P0301", "P0420", "P0999"]
        assert rows[0]["description"] == "Cylinder 1 misfire detected"
        assert rows[2]["description"] == "Generic powertrain diagnostic trouble code P0999"

        again = await client.post(
            f"{base}/codes/read", headers=headers, json={"codes": ["P0301"]}
        )
        assert again.status_code == 200
        assert again.json()[0]["code"] == "P0301"

        bad = await client.post(
            f"{base}/codes/read", headers=headers, json={"codes": ["   "]}
        )
        assert bad.status_code == 422
        too_long = await client.post(
            f"{base}/codes/read", headers=headers, json={"codes": ["P" * 17]}
        )
        assert too_long.status_code == 422

        cleared = await client.post(f"{base}/codes/clear", headers=headers)
        assert cleared.status_code == 200, cleared.text
        payload = cleared.json()
        assert payload["cleared"] == 3
        descriptions = {c["code"]: c["description"] for c in payload["codes"]}
        assert descriptions["P0301"] == "Cylinder 1 misfire detected"
        assert descriptions["P0999"].startswith("Generic powertrain")

        listed = await client.get(f"{base}/codes", headers=headers)
        assert listed.json() == []

        disabled = await _make_world(obd_enabled=False)
        r = await client.post(
            f"{disabled['base']}/codes/read",
            headers={"Authorization": f"Bearer {disabled['token']}"},
            json={"codes": ["P0301"]},
        )
        assert r.status_code == 403


@pytest.mark.asyncio
async def test_diagnostic_request_includes_enriched_dtc_details(monkeypatch) -> None:
    world = await _make_world()
    headers = {"Authorization": f"Bearer {world['token']}"}
    captured: dict = {}

    async def fake_run(payload: dict) -> dict:
        captured.update(payload)
        return {
            "summary": "Misfire on cylinder 1",
            "severity": "medium",
            "estimated_cost": 250.0,
            "items": [],
            "parts_needed": ["spark plug"],
            "recommended_actions": ["replace spark plug"],
            "model": "fake",
        }

    monkeypatch.setattr("app.api.v1.diagnostics.run_diagnostics", fake_run)
    monkeypatch.setattr("app.api.v1.diagnostics.queue_embedding", lambda *a, **k: None)

    async with _client() as client:
        r = await client.post(
            f"/api/v1/vehicles/{world['vehicle_id']}/diagnostics",
            headers=headers,
            json={"symptoms": "rough idle and shaking", "obd_codes": ["p0301", "P0171"]},
        )
        assert r.status_code == 200, r.text
        assert r.json()["summary"] == "Misfire on cylinder 1"
        assert captured["obd_codes"] == ["p0301", "P0171"]
        assert captured["dtc_details"] == [
            {"code": "P0301", "description": "Cylinder 1 misfire detected"},
            {"code": "P0171", "description": "System too lean (bank 1)"},
        ]
