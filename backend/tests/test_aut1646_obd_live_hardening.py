"""AUT-1646: OBD live-session quotas, WS bounds and stopped-session enforcement."""

import uuid

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool
from starlette.websockets import WebSocketDisconnect

from app.api.deps import get_db
from app.core.config import settings
from app.core.security import create_access_token
from app.db.session import Base
from app.main import app
from app.models.user import User
from app.models.vehicle import Vehicle
from tests.test_aut1568_obd_live_ws import _close, _expect_close, _setup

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
    yield
    app.dependency_overrides.pop(get_db, None)


async def _make_world() -> dict:
    suffix = uuid.uuid4().hex[:8]
    async with SessionLocal() as db:
        user = User(
            email=f"obd1646-{suffix}@example.com",
            display_name="OBD Tester",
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
        other = Vehicle(user_id=user.id, nickname="Second", odometer_km=1000)
        db.add(other)
        await db.commit()
        await db.refresh(other)
        user_id, vehicle_id, other_id = user.id, vehicle.id, other.id
    return {
        "token": create_access_token(user_id),
        "base": f"/api/v1/vehicles/{vehicle_id}/obd",
        "other_base": f"/api/v1/vehicles/{other_id}/obd",
    }


def _client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


@pytest.mark.asyncio
async def test_active_session_quotas(monkeypatch) -> None:
    monkeypatch.setattr(settings, "OBD_MAX_ACTIVE_SESSIONS_PER_VEHICLE", 1)
    monkeypatch.setattr(settings, "OBD_MAX_ACTIVE_SESSIONS_PER_USER", 5)
    world = await _make_world()
    headers = {"Authorization": f"Bearer {world['token']}"}
    async with _client() as client:
        r = await client.post(f"{world['base']}/sessions", headers=headers)
        assert r.status_code == 201, r.text
        r = await client.post(f"{world['base']}/sessions", headers=headers)
        assert r.status_code == 429, r.text

    monkeypatch.setattr(settings, "OBD_MAX_ACTIVE_SESSIONS_PER_VEHICLE", 5)
    monkeypatch.setattr(settings, "OBD_MAX_ACTIVE_SESSIONS_PER_USER", 1)
    world = await _make_world()
    headers = {"Authorization": f"Bearer {world['token']}"}
    async with _client() as client:
        r = await client.post(f"{world['base']}/sessions", headers=headers)
        assert r.status_code == 201, r.text
        r = await client.post(f"{world['other_base']}/sessions", headers=headers)
        assert r.status_code == 429, r.text


@pytest.mark.asyncio
async def test_sample_quota_and_export_cap(monkeypatch) -> None:
    monkeypatch.setattr(settings, "OBD_MAX_SAMPLES_PER_SESSION", 2)
    monkeypatch.setattr(settings, "OBD_EXPORT_MAX_ROWS", 1)
    world = await _make_world()
    headers = {"Authorization": f"Bearer {world['token']}"}
    async with _client() as client:
        sid = (await client.post(f"{world['base']}/sessions", headers=headers)).json()["id"]
        url = f"{world['base']}/sessions/{sid}/samples"
        r = await client.post(
            url, headers=headers, json={"samples": [{"rpm": 1000}, {"rpm": 1100}]}
        )
        assert r.status_code == 201, r.text
        over = await client.post(url, headers=headers, json={"samples": [{"rpm": 1200}]})
        assert over.status_code == 413, over.text
        batch = await client.post(
            url, headers=headers, json={"samples": [{"rpm": 1300}, {"rpm": 1400}]}
        )
        assert batch.status_code == 413, batch.text
        export = await client.get(
            f"{world['base']}/sessions/{sid}/export", headers=headers
        )
        assert export.status_code == 413, export.text


def test_ws_closes_when_session_stopped_midstream() -> None:
    client, db, ctx = _setup()
    try:
        with client.websocket_connect(ctx["url"] + f"?token={ctx['token']}") as ws:
            assert ws.receive_json()["event"] == "connected"
            db.session.status = "stopped"
            ws.send_json({"rpm": 1500})
            with pytest.raises(WebSocketDisconnect) as exc:
                ws.receive_json()
            assert exc.value.code == 4409
    finally:
        _close(client)


def test_ws_enforces_frame_size_and_rate_and_sample_cap(monkeypatch) -> None:
    monkeypatch.setattr(settings, "OBD_WS_MAX_FRAME_BYTES", 32)
    client, _, ctx = _setup()
    try:
        with client.websocket_connect(ctx["url"] + f"?token={ctx['token']}") as ws:
            assert ws.receive_json()["event"] == "connected"
            ws.send_text("x" * 64)
            with pytest.raises(WebSocketDisconnect) as exc:
                ws.receive_json()
            assert exc.value.code == 1009
    finally:
        _close(client)

    monkeypatch.setattr(settings, "OBD_WS_MAX_FRAME_BYTES", 8192)
    monkeypatch.setattr(settings, "OBD_WS_MAX_FRAMES_PER_SEC", 1)
    client, _, ctx = _setup()
    try:
        with client.websocket_connect(ctx["url"] + f"?token={ctx['token']}") as ws:
            assert ws.receive_json()["event"] == "connected"
            ws.send_json({"rpm": 1500})
            assert ws.receive_json()["event"] == "sample"
            ws.send_json({"rpm": 1600})
            with pytest.raises(WebSocketDisconnect) as exc:
                ws.receive_json()
            assert exc.value.code == 4429
    finally:
        _close(client)

    monkeypatch.setattr(settings, "OBD_WS_MAX_FRAMES_PER_SEC", 100)
    monkeypatch.setattr(settings, "OBD_MAX_SAMPLES_PER_SESSION", 1)
    client, db, ctx = _setup()
    try:
        with client.websocket_connect(ctx["url"] + f"?token={ctx['token']}") as ws:
            assert ws.receive_json()["event"] == "connected"
            ws.send_json({"rpm": 1500})
            assert ws.receive_json()["event"] == "sample"
            ws.send_json({"rpm": 1600})
            with pytest.raises(WebSocketDisconnect) as exc:
                ws.receive_json()
            assert exc.value.code == 4429
        assert len(db.added) == 1
    finally:
        _close(client)


def test_ws_rejects_stopped_at_handshake_still() -> None:
    client, _, ctx = _setup(status="stopped")
    try:
        _expect_close(client, ctx["url"] + f"?token={ctx['token']}", 4409)
    finally:
        _close(client)
