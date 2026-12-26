"""AUT-908: Platform feature flag registry.

Centralises the environment-driven feature booleans in ``app/core/config.py``
into one discoverable registry so the platform answers "is feature X enabled?"
in a single place and fails closed on unknown flag names.
"""

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.core.config import settings
from app.core.features import KNOWN_FLAGS, is_enabled, snapshot


@pytest.mark.parametrize(
    "flag,attr",
    [
        ("ai.enabled", "AI_ENABLED"),
        ("self_signup.enabled", "SELF_SIGNUP_ENABLED"),
        ("mfa.enforced", "MFA_ENFORCED"),
        ("license.enabled", "LICENSE_ENABLED"),
        ("social.feature", "SOCIAL_FEATURE_ENABLED"),
        ("social.federation", "SOCIAL_FEDERATION_ENABLED"),
        ("demo.mode", "DEMO_MODE"),
        ("backup.enabled", "BACKUP_ENABLED"),
        ("backup.offsite", "BACKUP_OFFSITE_ENABLED"),
        ("fuel.nsw.enabled", "FUEL_NSW_ENABLED"),
        ("fuel.vic.enabled", "FUEL_VIC_ENABLED"),
        ("fuel.qld.open_fallback", "FUEL_QLD_USE_OPEN_FALLBACK"),
    ],
)
def test_is_enabled_reads_settings(monkeypatch: pytest.MonkeyPatch, flag: str, attr: str) -> None:
    monkeypatch.setattr(settings, attr, True)
    assert is_enabled(flag) is True
    monkeypatch.setattr(settings, attr, False)
    assert is_enabled(flag) is False


def test_unknown_flag_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "AI_ENABLED", True)
    with pytest.raises(ValueError, match="unknown feature flag"):
        is_enabled("does.not.exist")


def test_snapshot_matches_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "AI_ENABLED", True)
    monkeypatch.setattr(settings, "SELF_SIGNUP_ENABLED", False)
    snap = snapshot()
    assert snap["ai.enabled"] is True
    assert snap["self_signup.enabled"] is False
    expected = {
        flag.name: bool(getattr(settings, flag.settings_attr, flag.default))
        for flag in KNOWN_FLAGS
    }
    assert snap == expected


@pytest.mark.asyncio
async def test_auth_config_exposes_features() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/v1/auth/config")
    assert resp.status_code == 200
    body = resp.json()
    for key in ("signup_enabled", "mfa_enforced", "license_enabled", "app_version", "features"):
        assert key in body, key
    assert isinstance(body["features"], dict)
    assert body["features"]["ai.enabled"] is settings.AI_ENABLED
