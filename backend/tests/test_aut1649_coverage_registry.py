"""AUT-1649: coverage registry, versioned matrix v1, and feature flag."""

import asyncio

from httpx import ASGITransport, AsyncClient

from app.core.config import settings
from app.main import app
from app.services.coverage_registry import get_coverage_matrix


def _get_matrix():
    async def _run():
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            return await client.get("/api/v1/coverage/matrix")

    return asyncio.run(_run())


def test_registry_v1_generic_only_and_versioned():
    matrix = get_coverage_matrix()
    assert matrix["coverageVersion"] == "coverage-v1"
    assert matrix["enhancedCoverage"] == "none"
    assert set(matrix["tiers"]) == {"generic", "enhanced", "limited"}
    assert matrix["rows"] == [
        {
            "key": "*|*|*",
            "make": "*",
            "model": "*",
            "year": "*",
            "tier": "generic",
            "enhanced": "none",
            "status": "generic_only",
        }
    ]
    assert set(matrix["reasonCodes"]) == {
        "adapter_unsupported",
        "firmware_unsupported",
        "make_not_covered",
        "model_year_not_covered",
        "license_unavailable",
        "module_no_response",
        "timeout",
    }


def test_flag_default_off_and_rollback():
    original = settings.ENHANCED_COVERAGE_ENABLED
    try:
        assert settings.ENHANCED_COVERAGE_ENABLED is False
        resp = _get_matrix()
        assert resp.status_code == 200
        body = resp.json()
        assert body["coverageVersion"] == "coverage-v1"
        assert body["enhancedCoverageEnabled"] is False
        assert body["enhancedCoverage"] == "none"
        assert all(row["enhanced"] == "none" for row in body["rows"])

        settings.ENHANCED_COVERAGE_ENABLED = True
        body = _get_matrix().json()
        assert body["enhancedCoverageEnabled"] is True
        assert body["enhancedCoverage"] == "none"
        assert all(row["tier"] == "generic" and row["enhanced"] == "none" for row in body["rows"])

        settings.ENHANCED_COVERAGE_ENABLED = False
        body = _get_matrix().json()
        assert body["enhancedCoverageEnabled"] is False
        assert all(row["tier"] == "generic" and row["enhanced"] == "none" for row in body["rows"])
    finally:
        settings.ENHANCED_COVERAGE_ENABLED = original


def test_flag_parses_from_env(monkeypatch):
    from app.core.config import Settings

    monkeypatch.delenv("ENHANCED_COVERAGE_ENABLED", raising=False)
    assert Settings().ENHANCED_COVERAGE_ENABLED is False
    monkeypatch.setenv("ENHANCED_COVERAGE_ENABLED", "true")
    assert Settings().ENHANCED_COVERAGE_ENABLED is True
    monkeypatch.setenv("ENHANCED_COVERAGE_ENABLED", "false")
    assert Settings().ENHANCED_COVERAGE_ENABLED is False
