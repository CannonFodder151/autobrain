"""Regression tests for AUT-2437: gate /ws/fleet/telemetry with authenticate_ws.

Unauthenticated clients must be rejected (fail closed) and an authenticated
client must receive the ``connected`` event.
"""

import os

os.environ["SECRET_KEY"] = "test-secret"
os.environ["DATABASE_URL"] = "postgresql+asyncpg://test:test@localhost/test"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from starlette.websockets import WebSocketDisconnect  # noqa: E402

from app.api.deps import get_db  # noqa: E402
from app.core.security import create_access_token  # noqa: E402
from app.main import app  # noqa: E402

class _FakeUser:
    def __init__(self, user_id: str, is_active: bool = True) -> None:
        self.id = user_id
        self.is_active = is_active
        self.token_version = 0

class _StubDB:
    def __init__(self, users: dict[str, _FakeUser]) -> None:
        self._users = users

    async def get(self, model, user_id: str):
        return self._users.get(user_id)

@pytest.fixture()
def client():
    db = _StubDB({"alice": _FakeUser("alice")})

    async def _override_db():
        yield db

    c = TestClient(app)
    app.dependency_overrides[get_db] = _override_db
    yield c
    app.dependency_overrides.pop(get_db, None)
    c.close()

def test_ws_fleet_telemetry_rejects_anonymous(client: TestClient) -> None:
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect("/ws/fleet/telemetry"):
            pass
    assert exc_info.value.code == 4401

def test_ws_fleet_telemetry_rejects_bad_token(client: TestClient) -> None:
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect("/ws/fleet/telemetry?token=not-a-real-token"):
            pass
    assert exc_info.value.code == 4401

def test_ws_fleet_telemetry_accepts_authed(client: TestClient) -> None:
    token = create_access_token("alice")
    with client.websocket_connect(f"/ws/fleet/telemetry?token={token}") as ws:
        data = ws.receive_text()
    assert '"event":"connected"' in data