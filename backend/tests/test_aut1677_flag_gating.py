"""AUT-1677 / AUT-405 Phase 1: flag gating verification (no DB required).

Verifies that both insights-pack routes are gated behind INSIGHTS_PACK_ENABLED:
- flag off -> HTTP 404 (clients hide the entry, no crash/error toast)
- flag on  -> routes proceed
Default is false; rollback = unset/set false + restart.
"""

from fastapi import HTTPException

from app.api.v1 import insights_pack


def test_flag_off_returns_404(monkeypatch):
    monkeypatch.setattr(insights_pack.settings, "INSIGHTS_PACK_ENABLED", False)
    try:
        insights_pack._require_enabled()
    except HTTPException as exc:
        assert exc.status_code == 404
        assert exc.detail == "Not found"
    else:
        raise AssertionError("expected HTTPException 404 when flag is off")


def test_flag_on_passes_through(monkeypatch):
    monkeypatch.setattr(insights_pack.settings, "INSIGHTS_PACK_ENABLED", True)
    # Should not raise.
    insights_pack._require_enabled()


def test_default_flag_is_false():
    from app.core.config import settings

    assert settings.INSIGHTS_PACK_ENABLED is False
