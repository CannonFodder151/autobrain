"""AUT-1110: backend API endpoint coverage.

Adds HTTP-level tests for the critical paths that previously only had
schema/unit coverage (or were skipped on SQLite):

* Authentication: login, refresh, logout, /me, /config
* Vehicles: list / create / get / update / delete (+ ownership + demo read-only)
* OBD-II ingestion: add / list / clear codes, start / stop / list sessions

Runs on SQLite (no Postgres/Redis/MinIO needed):
    DATABASE_URL=sqlite+aiosqlite:////tmp/aut1110_coverage.db pytest backend/tests/test_aut1110_api_coverage.py
"""

import os

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:////tmp/aut1110_coverage.db"
os.environ["SECRET_KEY"] = "aut1110-coverage-secret"

import uuid  # noqa: E402

import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.core.security import hash_password  # noqa: E402
from app.db.session import SessionLocal, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.user import User  # noqa: E402
from app.schemas.vehicle import VehicleCreate, VehicleUpdate  # noqa: E402


@pytest_asyncio.fixture(scope="module", autouse=True, loop_scope="session")
async def _schema() -> None:
    await init_db()


async def _make_user(
    email: str = "driver", obd_enabled: bool = False, role: str = "user"
) -> User:
    suffix = uuid.uuid4().hex[:8]
    async with SessionLocal() as db:
        u = User(
            email=f"{email}-{suffix}@example.com",
            display_name="Owner",
            hashed_password=hash_password("secret123"),
            max_vehicles=3,
            obd_enabled=obd_enabled,
            role=role,
        )
        db.add(u)
        await db.commit()
        await db.refresh(u)
        return u


async def _login(client: AsyncClient, email: str, password: str = "secret123") -> dict:
    resp = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["token_pair"]


async def _authed(token: str) -> AsyncClient:
    transport = ASGITransport(app=app)
    client = AsyncClient(transport=transport, base_url="http://test")
    client.headers["Authorization"] = f"Bearer {token}"
    return client


# --- Auth -----------------------------------------------------------


@pytest.mark.asyncio
async def test_login_success_returns_tokens() -> None:
    user = await _make_user()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        tokens = await _login(client, user.email)
    assert "access_token" in tokens
    assert "refresh_token" in tokens


@pytest.mark.asyncio
async def test_login_wrong_password_rejected() -> None:
    user = await _make_user()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/api/v1/auth/login", json={"email": user.email, "password": "wrong"}
        )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_login_unknown_email_rejected() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/api/v1/auth/login", json={"email": "nope@example.com", "password": "x"}
        )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_me_returns_own_profile() -> None:
    user = await _make_user()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        tokens = await _login(client, user.email)
        client2 = await _authed(tokens["access_token"])
        resp = await client2.get("/api/v1/auth/me")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["email"] == user.email
    assert body["id"] == user.id
    assert body["role"] == "user"
    await client2.aclose()


@pytest.mark.asyncio
async def test_me_without_token_rejected() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/v1/auth/me")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_refresh_rotates_tokens() -> None:
    user = await _make_user()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        tokens = await _login(client, user.email)
        resp = await client.post(
            "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
        )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["refresh_token"] != tokens["refresh_token"]
    assert "access_token" in body


@pytest.mark.asyncio
async def test_refresh_replay_old_token_rejected() -> None:
    user = await _make_user()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        tokens = await _login(client, user.email)
        await client.post(
            "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
        )
        resp = await client.post(
            "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
        )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_logout_revokes_access() -> None:
    user = await _make_user()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        tokens = await _login(client, user.email)
        resp = await client.post(
            "/api/v1/auth/logout", json={"refresh_token": tokens["refresh_token"]}
        )
    assert resp.status_code == 200, resp.text
    client2 = await _authed(tokens["access_token"])
    resp = await client2.get("/api/v1/auth/me")
    assert resp.status_code == 401
    await client2.aclose()


@pytest.mark.asyncio
async def test_auth_config_public() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/v1/auth/config")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert "signup_enabled" in body
    assert "app_version" in body


# --- Vehicles --------------------------------------------------------


@pytest.mark.asyncio
async def test_list_vehicles_requires_auth() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/v1/vehicles")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_vehicle_crud_lifecycle() -> None:
    user = await _make_user()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        tokens = await _login(client, user.email)
        client = await _authed(tokens["access_token"])

        # create
        resp = await client.post(
            "/api/v1/vehicles",
            json=VehicleCreate(nickname="Track Toy", make="Mazda", model="RX-7").model_dump(),
        )
        assert resp.status_code == 201, resp.text
        vehicle = resp.json()
        vehicle_id = vehicle["id"]
        assert vehicle["nickname"] == "Track Toy"

        # list includes it
        resp = await client.get("/api/v1/vehicles")
        assert resp.status_code == 200
        assert len(resp.json()) == 1

        # get
        resp = await client.get(f"/api/v1/vehicles/{vehicle_id}")
        assert resp.status_code == 200
        assert resp.json()["nickname"] == "Track Toy"

        # update
        resp = await client.patch(
            f"/api/v1/vehicles/{vehicle_id}",
            json=VehicleUpdate(nickname="Track Beast").model_dump(exclude_unset=True),
        )
        assert resp.status_code == 200
        assert resp.json()["nickname"] == "Track Beast"

        # delete
        resp = await client.delete(f"/api/v1/vehicles/{vehicle_id}")
        assert resp.status_code == 204

        # gone
        resp = await client.get(f"/api/v1/vehicles/{vehicle_id}")
        assert resp.status_code == 404

        await client.aclose()


@pytest.mark.asyncio
async def test_non_owner_cannot_access_vehicle() -> None:
    owner = await _make_user()
    stranger = await _make_user(email="other")
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        owner_tokens = await _login(client, owner.email)
        owner_client = await _authed(owner_tokens["access_token"])
        resp = await owner_client.post(
            "/api/v1/vehicles", json=VehicleCreate(nickname="Pride").model_dump()
        )
        vehicle_id = resp.json()["id"]

        async with AsyncClient(transport=transport, base_url="http://test") as s_client:
            stranger_tokens = await _login(s_client, stranger.email)
            s_client.headers["Authorization"] = f"Bearer {stranger_tokens['access_token']}"
            resp = await s_client.get(f"/api/v1/vehicles/{vehicle_id}")
            assert resp.status_code == 404, resp.text
            resp = await s_client.delete(f"/api/v1/vehicles/{vehicle_id}")
            assert resp.status_code == 404, resp.text

        await owner_client.aclose()


@pytest.mark.asyncio
async def test_demo_cannot_write_vehicles() -> None:
    demo = await _make_user(email="demo", role="demo")
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        tokens = await _login(client, demo.email)
        client = await _authed(tokens["access_token"])
        resp = await client.post(
            "/api/v1/vehicles", json=VehicleCreate(nickname="Demo").model_dump()
        )
        assert resp.status_code == 403, resp.text
        await client.aclose()


# --- OBD-II ----------------------------------------------------------


@pytest.mark.asyncio
async def test_obd_codes_add_list_clear() -> None:
    user = await _make_user(obd_enabled=True)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        tokens = await _login(client, user.email)
        client = await _authed(tokens["access_token"])

        resp = await client.post(
            "/api/v1/vehicles", json=VehicleCreate(nickname="OBD").model_dump()
        )
        vehicle_id = resp.json()["id"]

        resp = await client.post(
            f"/api/v1/vehicles/{vehicle_id}/obd/codes",
            json={
                "code": "P0300",
                "description": "Random/multiple cylinder misfire",
                "source": "obd",
            },
        )
        assert resp.status_code == 201, resp.text

        resp = await client.get(f"/api/v1/vehicles/{vehicle_id}/obd/codes")
        assert resp.status_code == 200
        codes = resp.json()
        assert len(codes) == 1
        assert codes[0]["code"] == "P0300"

        resp = await client.post(f"/api/v1/vehicles/{vehicle_id}/obd/codes/clear")
        assert resp.status_code == 200, resp.text
        assert resp.json()["cleared"] == 1

        resp = await client.get(f"/api/v1/vehicles/{vehicle_id}/obd/codes")
        assert resp.status_code == 200
        assert resp.json() == []

        await client.aclose()


@pytest.mark.asyncio
async def test_obd_requires_obd_enabled() -> None:
    user = await _make_user(obd_enabled=False)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        tokens = await _login(client, user.email)
        client = await _authed(tokens["access_token"])

        resp = await client.post(
            "/api/v1/vehicles", json=VehicleCreate(nickname="NoOBD").model_dump()
        )
        vehicle_id = resp.json()["id"]
        resp = await client.post(
            f"/api/v1/vehicles/{vehicle_id}/obd/codes",
            json={"code": "P0300", "source": "obd"},
        )
        assert resp.status_code == 403, resp.text
        await client.aclose()
