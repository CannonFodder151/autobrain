"""AUT-2276: tests for uncovered auth/MFA routes (AUT-2151 gap cluster)."""

import os

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:////tmp/aut2276.db"
os.environ["SECRET_KEY"] = "aut2276-test-secret"
os.environ["MFA_ENFORCED"] = "true"
os.environ["SELF_SIGNUP_ENABLED"] = "true"

from app.core.config import settings as _settings  # noqa: E402
_settings.MFA_ENFORCED = True
_settings.SELF_SIGNUP_ENABLED = True

import uuid  # noqa: E402

import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.core.security import create_mfa_token, hash_password  # noqa: E402
from app.db.session import SessionLocal, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.user import User  # noqa: E402
from app.services.auth import token_pair  # noqa: E402


@pytest_asyncio.fixture(scope="module", autouse=True, loop_scope="session")
async def _reinit_schema() -> None:
    await init_db()


async def _make_user(mfa: bool = False, role: str = "user") -> User:
    suffix = uuid.uuid4().hex[:8]
    async with SessionLocal() as db:
        u = User(
            email=f"u{suffix}@example.com",
            display_name=f"User{suffix}",
            hashed_password=hash_password("Passw0rd!"),
            role=role,
            max_vehicles=3,
        )
        if mfa:
            import pyotp

            u.mfa_secret = pyotp.random_base32()
            u.mfa_enabled = True
        db.add(u)
        await db.commit()
        await db.refresh(u)
        return u


def _client():
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


@pytest.mark.asyncio
async def test_config_public() -> None:
    async with _client() as c:
        r = await c.get("/api/v1/auth/config")
    assert r.status_code == 200
    body = r.json()
    assert body["mfa_enforced"] is True
    assert body["signup_enabled"] is True


@pytest.mark.asyncio
async def test_login_mfa_required_then_verify() -> None:
    user = await _make_user(mfa=True)
    async with _client() as c:
        r = await c.post("/api/v1/auth/login", json={"email": user.email, "password": "Passw0rd!"})
        assert r.status_code == 200
        body = r.json()
        assert body["mfa_required"] is True
        mfa_token = body["mfa_token"]
        import pyotp

        code = pyotp.TOTP(user.mfa_secret).now()
        r2 = await c.post("/api/v1/auth/mfa/verify", json={"mfa_token": mfa_token, "code": code})
        assert r2.status_code == 200
        assert r2.json()["access_token"]


@pytest.mark.asyncio
async def test_login_bad_password() -> None:
    user = await _make_user()
    async with _client() as c:
        r = await c.post("/api/v1/auth/login", json={"email": user.email, "password": "wrong"})
    assert r.status_code == 401


@pytest.mark.asyncio
async def test_mfa_setup_session_enforced_flow() -> None:
    user = await _make_user()
    mfa_token = create_mfa_token(user.id)
    async with _client() as c:
        r = await c.post("/api/v1/auth/mfa/setup-session", json={"mfa_token": mfa_token})
    assert r.status_code == 200
    body = r.json()
    assert "secret" in body and "otpauth_url" in body


@pytest.mark.asyncio
async def test_mfa_complete_setup() -> None:
    user = await _make_user()
    mfa_token = create_mfa_token(user.id)
    async with _client() as c:
        await c.post("/api/v1/auth/mfa/setup-session", json={"mfa_token": mfa_token})
        async with SessionLocal() as db:
            fresh = await db.get(User, user.id)
            secret = fresh.mfa_secret
        import pyotp

        code = pyotp.TOTP(secret).now()
        r = await c.post("/api/v1/auth/mfa/complete-setup", json={"mfa_token": mfa_token, "code": code})
    assert r.status_code == 200
    assert r.json()["access_token"]


@pytest.mark.asyncio
async def test_me_authenticated() -> None:
    user = await _make_user()
    pair = token_pair(user)
    async with _client() as c:
        r = await c.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {pair.access_token}"})
    assert r.status_code == 200
    assert r.json()["email"] == user.email


@pytest.mark.asyncio
async def test_mfa_self_service_setup_enable_disable() -> None:
    user = await _make_user()
    pair = token_pair(user)
    h = {"Authorization": f"Bearer {pair.access_token}"}
    async with _client() as c:
        r = await c.get("/api/v1/auth/mfa/setup", headers=h)
        assert r.status_code == 200
        secret = r.json()["secret"]
        import pyotp

        code = pyotp.TOTP(secret).now()
        r2 = await c.post("/api/v1/auth/mfa/enable", json={"code": code}, headers=h)
        assert r2.status_code == 200
        assert r2.json()["mfa_enabled"] is True
        r3 = await c.post("/api/v1/auth/mfa/disable", json={"code": code}, headers=h)
        assert r3.status_code == 200
        assert r3.json()["mfa_enabled"] is False


@pytest.mark.asyncio
async def test_password_reset_request_and_confirm() -> None:
    user = await _make_user()
    from app.core.security import create_password_reset_token

    token = create_password_reset_token(user.id)
    async with _client() as c:
        r = await c.post("/api/v1/auth/password-reset/request", json={"email": user.email})
        assert r.status_code == 200
        r2 = await c.post("/api/v1/auth/password-reset/confirm", json={"token": token, "new_password": "NewPassw0rd!"})
    assert r2.status_code == 200


@pytest.mark.asyncio
async def test_signup_public() -> None:
    suffix = uuid.uuid4().hex[:6]
    async with _client() as c:
        r = await c.post("/api/v1/auth/signup", json={"email": f"s{suffix}@example.com", "display_name": f"Disp{suffix}"})
    assert r.status_code == 201


@pytest.mark.asyncio
async def test_refresh_rotates_and_replay_rejected() -> None:
    user = await _make_user()
    pair = token_pair(user)
    async with _client() as c:
        r1 = await c.post("/api/v1/auth/refresh", json={"refresh_token": pair.refresh_token})
        assert r1.status_code == 200
        new_pair = r1.json()
        r2 = await c.post("/api/v1/auth/refresh", json={"refresh_token": pair.refresh_token})
    assert r2.status_code == 401  # old refresh token replayed after rotation


@pytest.mark.asyncio
async def test_logout_revokes_all_sessions() -> None:
    user = await _make_user()
    pair = token_pair(user)
    async with _client() as c:
        r = await c.post("/api/v1/auth/logout", json={"refresh_token": pair.refresh_token})
        assert r.status_code == 200
        r2 = await c.post("/api/v1/auth/refresh", json={"refresh_token": pair.refresh_token})
    assert r2.status_code == 401  # token_version bump invalidates it


@pytest.mark.asyncio
async def test_refresh_rejects_access_token() -> None:
    user = await _make_user()
    pair = token_pair(user)
    async with _client() as c:
        r = await c.post("/api/v1/auth/refresh", json={"refresh_token": pair.access_token})
    assert r.status_code == 401
