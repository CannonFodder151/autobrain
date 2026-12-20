"""AUT-1647: tighten OBD live sample/frame validation bounds."""

import json
import uuid

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.api.deps import get_db
from app.core.security import create_access_token
from app.db.session import Base
from app.main import app
from app.models.obd import ObdSession
from app.models.user import User
from app.models.vehicle import Vehicle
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


async def _make_world() -> dict:
    suffix = uuid.uuid4().hex[:8]
    async with SessionLocal() as db:
        user = User(
            email=f"obd-val-{suffix}@example.com",
            display_name="OBD Validation",
            hashed_password="x",
            role="user",
            max_vehicles=3,
            obd_enabled=True,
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
        "vehicle_id": vehicle_id,
        "base": f"/api/v1/vehicles/{vehicle_id}/obd",
    }


@pytest.mark.asyncio
async def test_rest_rejects_malformed_samples_without_persisting() -> None:
    world = await _make_world()
    headers = {"Authorization": f"Bearer {world['token']}"}
    base = world["base"]
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await client.post(f"{base}/sessions", headers=headers)
        assert r.status_code == 201, r.text
        session_id = r.json()["id"]
        url = f"{base}/sessions/{session_id}/samples"

        malformed = [
            '{"samples": [{}]}',
            '{"samples": [{"rpm": null, "lat": null}]}',
            '{"samples": [{"rpm": NaN}]}',
            '{"samples": [{"rpm": Infinity}]}',
            '{"samples": [{"lat": 91}]}',
            '{"samples": [{"lng": -181}]}',
            '{"samples": [{"captured_at": "2099-01-01T00:00:00Z"}]}',
            '{"samples": [{"rpm": 100, "unexpected": 1}]}',
        ]
        for body in malformed:
            resp = await client.post(
                url,
                headers={**headers, "Content-Type": "application/json"},
                content=body,
            )
            assert resp.status_code == 422, (body, resp.text)

        listed = await client.get(url, headers=headers)
        assert listed.status_code == 200
        assert listed.json() == []

        ok = await client.post(url, headers=headers, json={"samples": [{"rpm": 900}]})
        assert ok.status_code == 201, ok.text


@pytest.mark.asyncio
async def test_rest_rejects_malformed_snapshots() -> None:
    world = await _make_world()
    headers = {"Authorization": f"Bearer {world['token']}"}
    base = world["base"]
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        for payload in (
            {"dtc": "   "},
            {"dtc": "NOTACODE"},
            {"dtc": "P0301", "rpm": float("nan")},
            {"dtc": "P0301", "unexpected": True},
        ):
            resp = await client.post(
                f"{base}/freeze-frames",
                headers={**headers, "Content-Type": "application/json"},
                content=json.dumps(payload),
            )
            assert resp.status_code == 422, (payload, resp.text)

        readiness_base = {"mil": False, "dtc_count": 0, "ready": True}
        for monitors in (
            {"x": "a" * 200},
            {f"k{i}": 1 for i in range(33)},
            {"x": {"a": {"b": {"c": {"d": 1}}}}},
            {"x": float("nan")},
        ):
            body = {**readiness_base, "monitors": monitors}
            resp = await client.post(
                f"{base}/readiness",
                headers={**headers, "Content-Type": "application/json"},
                content=json.dumps(body),
            )
            assert resp.status_code == 422, (monitors, resp.text)


class _FakeUser:
    def __init__(self, user_id: str) -> None:
        self.id = user_id
        self.is_active = True
        self.token_version = 0
        self.obd_enabled = True
        self.role = "user"


class _FakeVehicle:
    def __init__(self, user_id: str) -> None:
        self.id = str(uuid.uuid4())
        self.user_id = user_id


class _FakeSession:
    def __init__(self, vehicle_id: str) -> None:
        self.id = str(uuid.uuid4())
        self.vehicle_id = vehicle_id
        self.status = "active"


class _StubDB:
    def __init__(self, user, vehicle, session) -> None:
        self.user = user
        self.vehicle = vehicle
        self.session = session
        self.added: list = []

    async def get(self, model, ident):
        if model is User and ident == self.user.id:
            return self.user
        if model is Vehicle and ident == self.vehicle.id:
            return self.vehicle
        if model is ObdSession and ident == self.session.id:
            return self.session
        return None

    def add(self, obj) -> None:
        if not getattr(obj, "id", None):
            obj.id = str(uuid.uuid4())
        self.added.append(obj)

    async def commit(self) -> None:
        return None

    async def refresh(self, obj) -> None:
        return None


def test_ws_rejects_malformed_samples_without_persisting() -> None:
    user = _FakeUser("alice-ws-val")
    vehicle = _FakeVehicle(user.id)
    session = _FakeSession(vehicle.id)
    db = _StubDB(user, vehicle, session)

    async def _override_db():
        yield db

    app.dependency_overrides[get_db] = _override_db
    client = TestClient(app)
    token = create_access_token(user.id)
    url = f"/api/v1/vehicles/{vehicle.id}/obd/sessions/{session.id}/live?token={token}"
    try:
        with client.websocket_connect(url) as ws:
            assert ws.receive_json()["event"] == "connected"
            for raw in (
                "{}",
                '{"rpm": null, "lat": null}',
                '{"rpm": NaN}',
                '{"rpm": Infinity}',
                '{"lat": -91}',
                '{"lng": 181}',
                '{"captured_at": "2099-01-01T00:00:00Z"}',
                '{"rpm": 100, "unexpected": 1}',
            ):
                ws.send_text(raw)
                assert ws.receive_json()["event"] == "error", raw
        assert db.added == []
    finally:
        app.dependency_overrides.pop(get_db, None)
        client.close()
