"""AUT-2047: unified VIN + plate + OBD2 fitment lookup.

Offline-only: VIN_LOOKUP_URL / REGO_LOOKUP_URL unset, so every path runs its
deterministic offline fallback with no network.
"""

import os

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ.setdefault("VIN_LOOKUP_URL", "")
os.environ.setdefault("REGO_LOOKUP_URL", "")

import pytest  # noqa: E402

from app.services import fitment as fitment_service  # noqa: E402


@pytest.mark.asyncio
async def test_vin_decode_offline_returns_make_and_year() -> None:
    result = await fitment_service.lookup_vin("1HGCM82633A004352")
    assert result["source"] == "vin"
    assert result["method"] == "decoded"
    assert result["make"] == "Honda"
    assert result["year"] == 2003
    assert result["vin"] == "1HGCM82633A004352"


@pytest.mark.asyncio
async def test_vin_invalid_format_returns_error() -> None:
    result = await fitment_service.lookup_vin("!!!")
    assert result["source"] == "vin"
    assert result["method"] == "invalid"
    assert "error" in result


@pytest.mark.asyncio
async def test_plate_fitment_uses_rego_heuristic() -> None:
    result = await fitment_service.resolve_plate_fitment("TCRWN123", state="VIC")
    assert result["source"] == "plate"
    assert result["make"] == "Toyota"
    assert result["model"] == "Crown"
    assert result["year"] == 1998


@pytest.mark.asyncio
async def test_plate_invalid_format_returns_error() -> None:
    result = await fitment_service.resolve_plate_fitment("!!!")
    assert result["source"] == "plate"
    assert result["method"] == "invalid"
    assert "error" in result


@pytest.mark.asyncio
async def test_obd2_fitment_decodes_obd2_vin() -> None:
    result = await fitment_service.resolve_obd2_fitment(obd2_vin="1HGCM82633A004352")
    assert result["source"] == "obd2"
    assert result["make"] == "Honda"
    assert result["year"] == 2003


@pytest.mark.asyncio
async def test_obd2_no_vin_returns_error() -> None:
    result = await fitment_service.resolve_obd2_fitment()
    assert result["source"] == "obd2"
    assert result["method"] == "invalid"
    assert "error" in result


@pytest.mark.asyncio
async def test_resolve_fitment_unifies_and_reports_consistency() -> None:
    data = await fitment_service.resolve_fitment(
        vin="1HGCM82633A004352",
        plate="TCRWN123",
        state="VIC",
        obd2_vin="1HGCM82633A004352",
    )
    assert data["count"] == 3
    assert data["primary"] is not None
    sources = {r["source"] for r in data["results"]}
    assert sources == {"vin", "plate", "obd2"}
    # VIN + OBD2 both decode to Honda/2003; plate decodes to Toyota/1997 -> inconsistent.
    assert data["consistent"] is False

    # Same VIN across all sources => consistent.
    data2 = await fitment_service.resolve_fitment(
        vin="1HGCM82633A004352",
        obd2_vin="1HGCM82633A004352",
    )
    assert data2["consistent"] is True
    assert data2["primary"]["make"] == "Honda"

