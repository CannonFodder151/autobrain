"""AUT-1568: OBD live WebSocket auth + ingest handshake (DB-free stub)."""

import uuid

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.api.deps import get_db
from app.core.security import create_access_token
from app.main import app
from app.models.obd import ObdSession
from app.models.user import User
from app.models.vehicle import Vehicle


class _FakeUser:
    def __init__(self, user_id: str, *, obd_enabled: bool = True, role: str = "user") -> None:
        self.id = user_id
        self.is_active = True
        self.token_version = 0
        self.obd_enabled = obd_enabled
        self.role = role


class _FakeVehicle:
    def __init__(self, user_id: str) -> None:
        self.id = str(uuid.uuid4())
        self.user_id = user_id


class _FakeSession:
    def __init__(self, vehicle_id: str, status: str = "active") -> None:
        self.id = str(uuid.uuid4())
        self.vehicle_id = vehicle_id
        self.status = status


class _StubDB:
    def __init__(self, user: _FakeUser, vehicle: _FakeVehicle, session: _FakeSession) -> None:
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

    async def scalar(self, stmt):
        return len(self.added)

    async def commit(self) -> None:
        return None

    async def refresh(self, obj) -> None:
        return None


def _setup(*, obd_enabled: bool = True, role: str = "user", status: str = "active"):
    user = _FakeUser("alice-ws", obd_enabled=obd_enabled, role=role)
    vehicle = _FakeVehicle(user.id)
    session = _FakeSession(vehicle.id, status=status)
    db = _StubDB(user, vehicle, session)

    async def _override_db():
        yield db

    client = TestClient(app)
    app.dependency_overrides[get_db] = _override_db
    return client, db, {
        "token": create_access_token(user.id),
        "url": f"/api/v1/vehicles/{vehicle.id}/obd/sessions/{session.id}/live",
        "veh": vehicle.id,
        "sid": session.id,
    }


def _close(client: TestClient) -> None:
    app.dependency_overrides.pop(get_db, None)
    client.close()


def test_ws_rejects_anonymous_and_bad_token() -> None:
    client, _, ctx = _setup()
    try:
        _expect_close(client, ctx["url"], 4401)
        _expect_close(client, ctx["url"] + "?token=not-a-token", 4401)
    finally:
        _close(client)


def _expect_close(client: TestClient, url: str, code: int) -> None:
    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect(url):
            pass
    assert exc.value.code == code


def test_ws_rejects_disabled_vehicle_and_stopped_session() -> None:
    client, _, ctx = _setup(obd_enabled=False)
    try:
        _expect_close(client, ctx["url"] + f"?token={ctx['token']}", 4403)
    finally:
        _close(client)

    client, _, ctx = _setup(status="stopped")
    try:
        _expect_close(client, ctx["url"] + f"?token={ctx['token']}", 4409)
    finally:
        _close(client)

    client, _, ctx = _setup()
    try:
        bad = ctx["url"].replace(ctx["sid"], "missing-session")
        _expect_close(client, bad + f"?token={ctx['token']}", 4404)
    finally:
        _close(client)


def test_ws_rejects_demo_role() -> None:
    client, _, ctx = _setup(role="demo")
    try:
        _expect_close(client, ctx["url"] + f"?token={ctx['token']}", 4403)
    finally:
        _close(client)


def test_ws_streams_and_persists_samples() -> None:
    client, db, ctx = _setup()
    try:
        with client.websocket_connect(ctx["url"] + f"?token={ctx['token']}") as ws:
            connected = ws.receive_json()
            assert connected["event"] == "connected"
            assert connected["payload"]["session_id"] == ctx["sid"]

            ws.send_text("not json")
            err = ws.receive_json()
            assert err["event"] == "error"

            ws.send_json({
                "rpm": 2400.5, "speed": 88.0, "coolant": 91.0,
                "load": 40.0, "maf": 15.5, "throttle": 25.0, "iat": 27.0,
                "lat": -33.9, "lng": 151.2,
            })
            msg = ws.receive_json()
            assert msg["event"] == "sample"
            assert msg["payload"]["rpm"] == 2400.5
            assert msg["payload"]["session_id"] == ctx["sid"]
        assert len(db.added) == 1
        assert db.added[0].speed == 88.0
    finally:
        _close(client)
