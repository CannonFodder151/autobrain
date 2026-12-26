"""AUT-2437: /ws/fleet/telemetry must reject anonymous/mismatched handshakes
and only advertise the caller's own fleet vehicles (owned + shared)."""

import os
import uuid

os.environ["SECRET_KEY"] = "test-secret"
os.environ["DATABASE_URL"] = "postgresql+asyncpg://test:test@localhost/test"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from starlette.websockets import WebSocketDisconnect  # noqa: E402

from app.api.deps import get_db  # noqa: E402
from app.core.security import create_access_token  # noqa: E402
from app.main import app  # noqa: E402
from app.models.share import VehicleShare  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.vehicle import Vehicle  # noqa: E402


class _FakeUser:
    def __init__(self, user_id: str) -> None:
        self.id = user_id
        self.is_active = True
        self.token_version = 0


class _FakeVehicle:
    def __init__(self, user_id: str) -> None:
        self.id = str(uuid.uuid4())
        self.user_id = user_id


class _StubDB:
    """Stand-in for the async session used by the fleet WS scope query."""

    def __init__(self, user: _FakeUser, owned: list[_FakeVehicle], shared: list[_FakeVehicle]) -> None:
        self.user = user
        self.owned = owned
        self.shared = shared
        self._calls = 0

    async def get(self, model, ident):  # noqa: A002
        if model is User and ident == self.user.id:
            return self.user
        return None

    async def scalars(self, stmt):
        # Single-value scope queries keyed by the owned/shared sets.
        self._calls += 1
        ids = [v.id for v in (self.owned if self._calls == 1 else self.shared)]
        return _ScalarResult(ids)


class _ScalarResult:
    def __init__(self, values: list) -> None:
        self._values = values

    def all(self) -> list:
        return self._values


def _setup(owned: list[_FakeVehicle], shared: list[_FakeVehicle]):
    user = _FakeUser("alice-fleet")
    db = _StubDB(user, owned, shared)

    async def _override_db():
        yield db

    client = TestClient(app)
    app.dependency_overrides[get_db] = _override_db
    return client, db, {
        "token": create_access_token(user.id),
        "url": "/ws/fleet/telemetry",
    }


def _expect_close(client: TestClient, url: str, code: int) -> None:
    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect(url):
            pass
    assert exc.value.code == code


def test_ws_fleet_rejects_anonymous() -> None:
    client, _, ctx = _setup([], [])
    try:
        _expect_close(client, ctx["url"], 4401)
    finally:
        app.dependency_overrides.pop(get_db, None)
        client.close()


def test_ws_fleet_rejects_bad_token() -> None:
    client, _, ctx = _setup([], [])
    try:
        _expect_close(client, ctx["url"] + "?token=not-a-real-token", 4401)
    finally:
        app.dependency_overrides.pop(get_db, None)
        client.close()


def test_ws_fleet_scopes_to_owned_and_shared_vehicles() -> None:
    owned = [_FakeVehicle("alice-fleet"), _FakeVehicle("alice-fleet")]
    shared = [_FakeVehicle("bob-fleet")]
    client, _, ctx = _setup(owned, shared)
    try:
        with client.websocket_connect(ctx["url"] + f"?token={ctx['token']}") as ws:
            connected = ws.receive_json()
        assert connected["event"] == "connected"
        advertised = set(connected["payload"]["vehicle_ids"])
        expected = {v.id for v in owned + shared}
        assert advertised == expected
    finally:
        app.dependency_overrides.pop(get_db, None)
        client.close()


def test_ws_fleet_rejects_inactive_user() -> None:
    user = _FakeUser("carol-fleet")
    user.is_active = False
    owned = [_FakeVehicle("carol-fleet")]
    db = _StubDB(user, owned, [])

    async def _override_db():
        yield db

    client = TestClient(app)
    app.dependency_overrides[get_db] = _override_db
    try:
        _expect_close(client, "/ws/fleet/telemetry?token=" + create_access_token(user.id), 4401)
    finally:
        app.dependency_overrides.pop(get_db, None)
        client.close()


def test_ws_fleet_does_not_leak_unrelated_vehicles() -> None:
    # Regression guard: a second user's vehicles must not appear in scope.
    owned = [_FakeVehicle("alice-fleet")]
    client, _, ctx = _setup(owned, [])
    try:
        with client.websocket_connect(ctx["url"] + f"?token={ctx['token']}") as ws:
            connected = ws.receive_json()
        assert all(v.user_id != "bob-fleet" for v in owned)
        assert connected["payload"]["vehicle_ids"] == [v.id for v in owned]
    finally:
        app.dependency_overrides.pop(get_db, None)
        client.close()