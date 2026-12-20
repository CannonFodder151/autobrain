"""Coverage-aware OBD-II diagnostic capability (AUT-401 Phase 0).

Phase 0 ships honest generic/diagnostic coverage labels, a versioned matrix,
explicit unsupported reason codes and privacy-safe telemetry. No licensed or
manufacturer-specific data is ingested here; the matrix is intentionally empty
until a legal/licensing-approved source is available (AUT-1625).
"""

from __future__ import annotations

import hashlib
from typing import Any

from sqlalchemy import text

from app.core.config import settings
from app.core.logging import get_logger
from app.models.obd import ObdCoverageEvent

logger = get_logger(__name__)

COVERAGE_VERSION = "1.0"

# Phase 0: generic OBD-II only. Enhanced rows will be added only after legal
# approval + adapter/firmware verification, with status="verified".
ENHANCED_COVERAGE_MATRIX: list[dict[str, Any]] = []

TIER_DESCRIPTIONS: dict[str, str] = {
    "generic": "Standard OBD-II data plus generic DTC descriptions.",
    "enhanced": "Manufacturer-specific data verified for this make/model/year and adapter.",
    "limited": "Adapter connected, but the requested enhanced capability is unavailable.",
}

REASON_MESSAGES: dict[str, str] = {
    "adapter_unsupported": "This adapter does not support enhanced diagnostics for this vehicle.",
    "firmware_unsupported": "The connected adapter firmware does not support enhanced diagnostics.",
    "make_not_covered": "Enhanced coverage is not available for this vehicle make.",
    "model_year_not_covered": "Enhanced coverage is not available for this model and model year.",
    "license_unavailable": "Enhanced manufacturer-specific diagnostics are not available yet.",
    "module_no_response": "The requested vehicle module did not respond.",
    "timeout": "The vehicle did not respond in time. Retry with the ignition on.",
}

REASON_CODES = tuple(REASON_MESSAGES)

TELEMETRY_EVENTS = (
    "session_started",
    "session_completed",
    "enhanced_request",
    "unsupported_enhanced_request",
    "tier_shown",
)

# Metric queries over privacy-safe telemetry (AUT-401 §6).
# vehicles_covered is registry-derived: see vehicles_covered() below (Phase 0: 0).
METRIC_QUERIES: dict[str, str] = {
    "pct_sessions_with_enhanced_data": (
        "SELECT COALESCE(100.0 * COUNT(DISTINCT CASE WHEN tier = 'enhanced' THEN session_id END) "
        "/ NULLIF(COUNT(DISTINCT CASE WHEN event = 'session_started' THEN session_id END), 0), 0.0) "
        "FROM obd_coverage_events"
    ),
    "unsupported_request_rate": (
        "SELECT COALESCE(100.0 * SUM(CASE WHEN event = 'unsupported_enhanced_request' THEN 1 ELSE 0 END) "
        "/ NULLIF(SUM(CASE WHEN event = 'enhanced_request' THEN 1 ELSE 0 END), 0), 0.0) "
        "FROM obd_coverage_events"
    ),
}


def _norm(value: Any) -> str:
    return str(value or "").strip().lower()


def _limited(reason: str, description_source: str | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {
        "tier": "limited",
        "reasonCode": reason,
        "reasonMessage": REASON_MESSAGES[reason],
        "coverageVersion": COVERAGE_VERSION,
    }
    if description_source:
        out["descriptionSource"] = description_source
    return out


def _registry_match(
    vehicle: Any, entries: list[dict[str, Any]]
) -> tuple[dict[str, Any] | None, str | None]:
    make = _norm(getattr(vehicle, "make", None))
    model = _norm(getattr(vehicle, "model", None))
    year = getattr(vehicle, "year", None)

    make_matches = [e for e in entries if _norm(e.get("make")) == make] if make else []
    if not make_matches:
        return None, "make_not_covered"

    model_matches = []
    for entry in make_matches:
        models = entry.get("models")
        if not models or model in {_norm(m) for m in models}:
            model_matches.append(entry)
    if not model_matches:
        return None, "model_year_not_covered"

    if year is None:
        return None, "model_year_not_covered"
    year_matches = []
    for entry in model_matches:
        years = entry.get("years") or []
        if int(year) in {int(y) for y in years if y is not None}:
            year_matches.append(entry)
    if not year_matches:
        return None, "model_year_not_covered"

    for entry in year_matches:
        if entry.get("status") == "verified":
            return entry, None
    return None, "license_unavailable"


def compute_coverage(
    vehicle: Any,
    *,
    enhanced_requested: bool = False,
    adapter_supported: bool | None = None,
    firmware_supported: bool | None = None,
    runtime_reason: str | None = None,
    registry: list[dict[str, Any]] | None = None,
    enabled: bool | None = None,
    description_source: str | None = None,
) -> dict[str, Any]:
    """Compute the server-side coverage tier for a vehicle response.

    Precedence for explicit enhanced requests: adapter capability -> firmware
    capability -> runtime failure -> feature flag/license -> registry match.
    Never silently falls back; every non-enhanced explicit request returns
    ``limited`` with an explicit reason code.
    """
    flag_on = settings.ENHANCED_COVERAGE_ENABLED if enabled is None else enabled
    entries = ENHANCED_COVERAGE_MATRIX if registry is None else registry

    if not enhanced_requested:
        tier = "generic"
        if flag_on:
            entry, reason = _registry_match(vehicle, entries)
            if entry is not None and reason is None:
                tier = "enhanced"
        out: dict[str, Any] = {"tier": tier, "coverageVersion": COVERAGE_VERSION}
        if description_source:
            out["descriptionSource"] = description_source
        return out

    if adapter_supported is False:
        return _limited("adapter_unsupported", description_source)
    if firmware_supported is False:
        return _limited("firmware_unsupported", description_source)
    if runtime_reason:
        if runtime_reason not in ("module_no_response", "timeout"):
            raise ValueError(f"unsupported runtime reason: {runtime_reason}")
        return _limited(runtime_reason, description_source)
    if not flag_on:
        return _limited("license_unavailable", description_source)

    entry, reason = _registry_match(vehicle, entries)
    if reason:
        return _limited(reason, description_source)
    assert entry is not None
    out = {"tier": "enhanced", "coverageVersion": COVERAGE_VERSION}
    if description_source:
        out["descriptionSource"] = description_source
    return out


def coverage_matrix(registry: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    entries = ENHANCED_COVERAGE_MATRIX if registry is None else registry
    verified = [e for e in entries if e.get("status") == "verified"]
    return {
        "coverageVersion": COVERAGE_VERSION,
        "phase": "phase0",
        "enhancedCoverage": "available" if verified else "none",
        "tiers": TIER_DESCRIPTIONS,
        "entries": entries,
        "reasonCodes": REASON_MESSAGES,
    }


def vehicles_covered(registry: list[dict[str, Any]] | None = None) -> int:
    """Unique verified make/model/year keys in the coverage registry."""
    entries = ENHANCED_COVERAGE_MATRIX if registry is None else registry
    keys: set[tuple[str, str, int | None]] = set()
    for entry in entries:
        if entry.get("status") != "verified":
            continue
        make = _norm(entry.get("make"))
        models = entry.get("models") or [None]
        years = entry.get("years") or [None]
        for model in models:
            for year in years:
                keys.add((make, _norm(model), int(year) if year is not None else None))
    return len(keys)


def vehicle_hash(vin: str | None) -> str | None:
    if not vin:
        return None
    raw = f"{settings.SECRET_KEY}:{vin}".encode()
    return hashlib.sha256(raw).hexdigest()


def telemetry_payload(
    event: str,
    vehicle: Any,
    coverage: dict[str, Any],
    *,
    session_id: str | None = None,
) -> dict[str, Any]:
    """Privacy-safe telemetry payload. Raw VIN is never included."""
    return {
        "event": event,
        "tier": coverage.get("tier"),
        "reason_code": coverage.get("reasonCode"),
        "description_source": coverage.get("descriptionSource"),
        "coverage_version": coverage.get("coverageVersion", COVERAGE_VERSION),
        "vehicle_make": getattr(vehicle, "make", None),
        "vehicle_model": getattr(vehicle, "model", None),
        "vehicle_year": getattr(vehicle, "year", None),
        "vehicle_hash": vehicle_hash(getattr(vehicle, "vin", None)),
        "session_id": session_id,
    }


def build_coverage_event(
    event: str,
    vehicle: Any,
    coverage: dict[str, Any],
    *,
    session_id: str | None = None,
) -> ObdCoverageEvent:
    payload = telemetry_payload(event, vehicle, coverage, session_id=session_id)
    logger.info(
        "obd_coverage_telemetry",
        **{k: v for k, v in payload.items() if k != "event"},
        telemetry_event=payload["event"],
    )
    return ObdCoverageEvent(**payload)


def add_coverage_event(
    db: Any,
    event: str,
    vehicle: Any,
    coverage: dict[str, Any],
    *,
    session_id: str | None = None,
) -> ObdCoverageEvent:
    row = build_coverage_event(event, vehicle, coverage, session_id=session_id)
    db.add(row)
    return row


async def coverage_metrics(db: Any) -> dict[str, Any]:
    pct_sessions = (await db.execute(text(METRIC_QUERIES["pct_sessions_with_enhanced_data"]))).scalar()
    unsupported_rate = (await db.execute(text(METRIC_QUERIES["unsupported_request_rate"]))).scalar()
    return {
        "coverageVersion": COVERAGE_VERSION,
        "pctSessionsWithEnhancedData": round(float(pct_sessions or 0), 2),
        "unsupportedRequestRate": round(float(unsupported_rate or 0), 2),
        "vehiclesCovered": vehicles_covered(),
    }
