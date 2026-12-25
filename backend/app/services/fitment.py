"""Unified fitment lookup (AUT-2047).

Resolves vehicle fitment (year/make/model/engine/transmission) from any of:
  * VIN — decoded offline via WMI/model-year tables, or via NHTSA vPIC when
    VIN_LOOKUP_URL is configured.
  * License plate — reuses the rego lookup heuristic (rego.py) so plate →
    fitment shares the same offline fallback.
  * OBD2 — an OBD2 scan can surface the vehicle VIN (Mode 09 / ECU
    identifier); that VIN is then decoded exactly like a direct VIN lookup.

All three paths converge on the same canonical FitmentResult shape so results
are consistent across methods. Every method degrades deterministically
offline — no external provider is required.
"""

from __future__ import annotations

import hashlib
from typing import Any

import httpx

from app.core.config import settings
from app.core.logging import get_logger
from app.schemas.fitment import FitmentResult

logger = get_logger(__name__)

# VIN model-year code (position 10) -> year. Covers 2001-2050 then repeats.
_YEAR_CODES: dict[str, int] = {
    "1": 2001, "2": 2002, "3": 2003, "4": 2004, "5": 2005,
    "6": 2006, "7": 2007, "8": 2008, "9": 2009,
    "A": 2010, "B": 2011, "C": 2012, "D": 2013, "E": 2014,
    "F": 2015, "G": 2016, "H": 2017, "J": 2018, "K": 2019,
    "L": 2020, "M": 2021, "N": 2022, "P": 2023, "R": 2024,
    "S": 2025, "T": 2026, "V": 2027, "W": 2028, "X": 2029,
    "Y": 2030,
}

# World Manufacturer Identifier (positions 1-3) -> manufacturer.
_WMI: dict[str, str] = {
    "1G": "GM", "1GC": "Chevrolet", "1H": "Honda", "1G1": "Chevrolet", "1GN": "Chevrolet",
    "1FA": "Ford", "1FB": "Ford", "1FD": "Ford", "1FT": "Ford",
    "1FM": "Ford", "1FV": "Ford", "1FTW": "Ford",
    "1N": "Nissan", "1N4": "Nissan", "1NX": "Toyota",  # NUMMI
    "1C": "Chrysler", "1C3": "Chrysler", "1C4": "Chrysler", "1C6": "Dodge",
    "1J": "Jeep", "1J4": "Jeep", "1J8": "Jeep",
    "2G": "GM", "2G1": "Chevrolet", "2G2": "Pontiac", "2G3": "Oldsmobile",
    "2F": "Ford", "2F1": "Ford", "2F2": "Mercury",
    "2C": "Chrysler", "2C3": "Dodge",
    "3G": "GM", "3G1": "Chevrolet", "3G2": "Pontiac",
    "3N": "Nissan", "3N1": "Nissan",
    "J": "Toyota", "JT": "Toyota", "JTD": "Toyota", "JTE": "Toyota",
    "JF1": "Subaru", "JF2": "Subaru",
    "JH": "Honda", "JHM": "Honda",
    "KM": "Hyundai", "KNA": "Kia",
    "KL": "GM", "KL1": "Chevrolet", "KL2": "Buick",
    "W": "VW", "WV": "VW", "WVW": "VW",
    "WBA": "BMW", "WBS": "BMW",
    "WAU": "Audi", "WV": "VW",
    "WD": "Mercedes-Benz", "WDB": "Mercedes-Benz",
    "SA": "Jaguar", "SAL": "Land Rover",
    "SC": "Bentley", "SH": "Honda",
    "SU": "Suzuki",
    "TN": "Aston Martin",
    "TR": "Audi",
    "YS": "Saab",
    "YV": "Volvo",
    "ZA": "Alfa Romeo", "ZB": "Lancia", "ZC": "Alfa Romeo",
    "ZD": "Ducati", "ZE": "Lamborghini", "ZF": "Fiat",
    "ZG": "Maserati", "ZH": "Ferrari", "ZH0": "Ferrari",
    "ZK": "Maserati", "ZM": "Fiat",
    "1M": "Freightliner",
}

# Minimal make -> default engine guess for heuristic completeness.
_DEFAULT_ENGINE: dict[str, str] = {
    "Toyota": "2.5L 4-cyl", "Honda": "1.5L Turbo", "Ford": "2.0L EcoBoost",
    "Chevrolet": "2.0L Turbo", "Nissan": "2.5L 4-cyl", "Hyundai": "2.0L 4-cyl",
    "Kia": "2.0L 4-cyl", "BMW": "2.0L Turbo", "Mercedes-Benz": "2.0L Turbo",
    "Audi": "2.0L Turbo", "Subaru": "2.5L Boxer", "Mazda": "2.5L 4-cyl",
    "Volkswagen": "1.4L Turbo", "Volvo": "2.0L Turbo", "Jeep": "3.6L V6",
    "Dodge": "5.7L HEMI V8", "Ram": "5.7L HEMI V8", "Tesla": "Electric",
}


def _clean_vin(vin: str) -> str:
    return "".join(ch for ch in vin.upper() if ch.isalnum())


def _valid_vin(vin: str) -> bool:
    return len(vin) == 17 and vin.isalnum() and set("IOQ").isdisjoint(vin)


def _vin_year(vin: str) -> int | None:
    code = vin[9]  # position 10 (0-indexed 9)
    return _YEAR_CODES.get(code)


def _vin_make(vin: str) -> str | None:
    for length in (3, 2, 1):
        wmi = vin[:length]
        if wmi in _WMI:
            return _WMI[wmi]
    return None


def _synthetic_vin(plate: str) -> str:
    digest = hashlib.sha256(plate.encode()).hexdigest().upper()
    return "6" + digest[:16]


def _offline_decode(vin: str) -> dict[str, Any]:
    """Decode a VIN offline. Never fabricates year/make — leaves None when unknown."""
    year = _vin_year(vin)
    make = _vin_make(vin)
    engine = _DEFAULT_ENGINE.get(make) if make else None
    return {
        "year": year,
        "make": make,
        "engine": engine,
        "transmission": None,
        "body_type": None,
    }


def _map_provider_vin(data: dict[str, Any]) -> dict[str, Any] | None:
    """Map a NHTSA vPIC (or similar) decode response onto the fitment schema."""
    if not isinstance(data, dict):
        return None
    results = data.get("Results")
    if not isinstance(results, list) or not results:
        return None
    row = results[0] if isinstance(results[0], dict) else {}

    def first(*aliases: str) -> str | None:
        for alias in aliases:
            val = row.get(alias)
            if val not in (None, "", "N/A", "n/a", "-", "Not Available"):
                return str(val)
        return None

    year_raw = first("ModelYear", "Model Year", "Year")
    year: int | None = None
    if year_raw:
        digits = "".join(ch for ch in year_raw if ch.isdigit())[:4]
        year = int(digits) if digits else None

    return {
        "year": year,
        "make": first("Make"),
        "model": first("Model"),
        "engine": first("Engine", "Engine Configuration", "Displacement"),
        "transmission": first("Transmission"),
        "body_type": first("Body Class", "Vehicle Type"),
        "vehicle_type": first("Vehicle Type"),
    }


async def lookup_vin(vin: str) -> dict[str, Any]:
    """Resolve fitment from a VIN. Provider first (NHTSA vPIC), offline fallback."""
    clean = _clean_vin(vin)
    if not _valid_vin(clean):
        return {"source": "vin", "method": "invalid", "error": "invalid VIN format"}

    if settings.VIN_LOOKUP_URL:
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.get(
                    settings.VIN_LOOKUP_URL,
                    params={"vin": clean},
                    headers={"X-API-Key": settings.VIN_LOOKUP_API_KEY} if settings.VIN_LOOKUP_API_KEY else {},
                )
                data = resp.json()
            mapped = _map_provider_vin(data)
            if mapped is not None:
                logger.info("fitment_vin_provider", vin=clean, year=mapped["year"], make=mapped["make"])
                return {"source": "vin", "method": "provider", **mapped, "vin": clean}
        except Exception as exc:
            logger.warning("fitment_vin_provider_failed_fallback", error=str(exc), vin=clean)

    decoded = _offline_decode(clean)
    confidence = "medium" if decoded["make"] and decoded["year"] else "low"
    return {
        "source": "vin", "method": "decoded", **decoded, "vin": clean,
        "confidence": confidence,
    }


async def resolve_plate_fitment(plate: str, state: str | None = None) -> dict[str, Any]:
    """Resolve fitment from a plate using the rego lookup (async)."""
    from app.services.rego import lookup_rego

    result = await lookup_rego(plate, state=state or "NSW", vehicle_type="car")
    if not result:
        return {"source": "plate", "method": "invalid", "error": "invalid plate format"}
    src = result.get("source", "heuristic")
    return {
        "source": "plate", "method": src,
        "year": result.get("year"), "make": result.get("make"), "model": result.get("model"),
        "engine": result.get("engine"), "transmission": result.get("transmission"),
        "body_type": result.get("body_type"), "colour": result.get("colour"),
        "plate": result.get("rego"), "state": result.get("state"),
        "vin": result.get("vin"), "matched": result.get("matched"),
        "confidence": "low" if src == "heuristic" else "high",
    }





async def resolve_obd2_fitment(obd2_vin: str | None = None, vehicle_vin: str | None = None) -> dict[str, Any]:
    """Resolve fitment from OBD2.

    Priority: explicit obd2_vin (read from the adapter, e.g. Mode 09 VIN),
    otherwise the vehicle's stored VIN (set via OBD on explicit user action).
    Either way it's a VIN decode — same code path as direct VIN lookup so the
    result is consistent with the VIN source.
    """
    vin = obd2_vin or vehicle_vin
    if not vin:
        return {"source": "obd2", "method": "invalid", "error": "no VIN available from OBD2"}
    decoded = await lookup_vin(vin)
    decoded["source"] = "obd2"
    decoded["method"] = "provider" if decoded.get("method") == "provider" else "decoded"
    decoded["confidence"] = decoded.get("confidence", "low")
    return decoded


def _primary(results: list[dict[str, Any]]) -> dict[str, Any] | None:
    ordered = [r for r in results if not r.get("error")]
    if not ordered:
        return results[0] if results else None
    # Prefer provider > decoded > heuristic; then higher confidence.
    rank = {"provider": 3, "decoded": 2, "heuristic": 1}
    conf = {"high": 3, "medium": 2, "low": 1}

    def score(r: dict[str, Any]) -> tuple:
        return (rank.get(r.get("method", ""), 0), conf.get(r.get("confidence", "low"), 0))

    return max(ordered, key=score)


def _consistent(results: list[dict[str, Any]]) -> bool:
    valid = [(r.get("make"), r.get("model"), r.get("year")) for r in results if not r.get("error")]
    if len(valid) < 2:
        return False
    first = valid[0]
    return all(v == first for v in valid)


async def resolve_fitment(
    *,
    vin: str | None = None,
    plate: str | None = None,
    state: str | None = None,
    obd2_vin: str | None = None,
    vehicle_vin: str | None = None,
) -> dict[str, Any]:
    """Run every requested lookup and return unified, consistent fitment."""
    results: list[dict[str, Any]] = []

    if vin:
        results.append(await lookup_vin(vin))
    if plate:
        results.append(await resolve_plate_fitment(plate, state=state))
    if obd2_vin or vehicle_vin:
        results.append(await resolve_obd2_fitment(obd2_vin=obd2_vin, vehicle_vin=vehicle_vin))

    primary = _primary(results)
    return {
        "results": results,
        "primary": primary,
        "consistent": _consistent(results),
        "count": len(results),
    }

