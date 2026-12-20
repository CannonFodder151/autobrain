"""Deterministic explainable service-plan builder (AUT-400 Phase 0).

Reuses the existing prediction gateway + deterministic fallback for the
numbers, while building every structured basis signal, priority, and safety
rationale server-side. Diagnostic-driven output is informational and never
replaces professional inspection.
"""

from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.diagnostic import Diagnostic
from app.models.service import ServiceRecord
from app.models.vehicle import Vehicle
from app.schemas.service_plan import (
    DiagnosticRef,
    PlanBasisItem,
    ServicePlanResponse,
    ServicePlanSuggestion,
)
from app.services import ai_client, ai_fallbacks
from app.services.service_records import list_completed_services

PLAN_VERSION = 1
PLAN_SERVICE_TYPES: tuple[str, ...] = (
    "scheduled",
    "tyre_rotation",
    "air_filter",
    "brake_fluid",
    "coolant",
    "transmission",
    "spark_plugs",
    "timing_belt",
    "brake_pads",
    "battery",
)
DIAGNOSTIC_SERVICE_TYPE = "diagnostic_inspection"
_LEGACY_OIL_TYPES = frozenset({"oil", "oil_change"})
_SAFETY_SEVERITIES = frozenset({"high", "critical"})


def _norm_type(value: str | None) -> str:
    raw = str(value or "scheduled").strip().lower()
    return "scheduled" if raw in _LEGACY_OIL_TYPES else raw


def _coerce_date(value: object) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


def _coerce_int(value: object, default: int) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _coerce_conf(value: object, default: float) -> float:
    try:
        parsed = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default
    return round(min(max(parsed, 0.0), 1.0), 2)


def _label(service_type: str) -> str:
    return service_type.replace("_", " ")


def _history_payload(history: list[ServiceRecord]) -> list[dict]:
    return [
        {
            "service_date": s.service_date.isoformat() if s.service_date else "",
            "odometer_km": s.odometer_km,
            "service_type": s.service_type,
            "description": s.description,
        }
        for s in history
    ]


def _valid_ai_result(result: object) -> bool:
    if not isinstance(result, dict):
        return False
    if result.get("next_due_km") is None:
        return False
    return _coerce_date(result.get("next_due_date")) is not None


def _service_basis(
    service_type: str,
    *,
    odo: int,
    today: date,
    interval_km: int,
    interval_months: int,
    make: str,
    last_same: ServiceRecord | None,
    history: list[ServiceRecord],
    next_due_km: int,
    next_due_date: date,
    due_in_km: int,
    due_in_days: int,
) -> list[PlanBasisItem]:
    label = _label(service_type)
    ref = last_same or (history[-1] if history else None)
    ref_date = ref.service_date.isoformat() if ref and ref.service_date else "unknown date"

    make_explanation = (
        f"Manufacturer-style interval for {label} is {interval_km:,} km / "
        f"{interval_months} months"
    )
    if make:
        make_explanation += f" for {make}"
    make_explanation += "."

    if last_same:
        history_explanation = (
            f"Last {label} service recorded at {last_same.odometer_km:,} km "
            f"on {ref_date}."
        )
        history_value = f"{last_same.odometer_km} km on {ref_date}"
    elif ref:
        history_explanation = (
            f"No prior {label} record; most recent vehicle service was at "
            f"{ref.odometer_km:,} km on {ref_date}."
        )
        history_value = f"{ref.odometer_km} km on {ref_date}"
    else:
        history_explanation = (
            "No completed service history recorded; interval estimated from "
            "the current odometer."
        )
        history_value = "none"

    if last_same and last_same.service_date:
        time_explanation = (
            f"{interval_months}-month interval from the last {label} service on "
            f"{ref_date}; next due {next_due_date.isoformat()}."
        )
    elif ref and ref.service_date:
        time_explanation = (
            f"{interval_months}-month interval from the most recent service on "
            f"{ref_date}; next due {next_due_date.isoformat()}."
        )
    else:
        time_explanation = (
            f"{interval_months}-month interval from today; next due "
            f"{next_due_date.isoformat()}."
        )

    return [
        PlanBasisItem(
            signal="make_interval",
            explanation=make_explanation,
            value=f"{interval_km} km / {interval_months} months",
        ),
        PlanBasisItem(
            signal="service_history",
            explanation=history_explanation,
            value=history_value,
        ),
        PlanBasisItem(
            signal="mileage",
            explanation=(
                f"Odometer is {odo:,} km; next due at {next_due_km:,} km "
                f"({due_in_km:,} km remaining)."
            ),
            value=f"{odo} km current / {next_due_km} km next due",
        ),
        PlanBasisItem(
            signal="time",
            explanation=time_explanation,
            value=next_due_date.isoformat(),
        ),
    ]


async def _build_service_suggestion(
    vehicle: Vehicle,
    service_type: str,
    history: list[ServiceRecord],
    history_payload: list[dict],
    odo: int,
    today: date,
) -> ServicePlanSuggestion:
    same = [s for s in history if _norm_type(s.service_type) == service_type]
    last_same = same[-1] if same else None

    payload = {
        "service_type": service_type,
        "odometer_km": odo,
        "last_service_km": last_same.odometer_km if last_same else None,
        "last_service_days_ago": (
            max((today - last_same.service_date).days, 0)
            if last_same and last_same.service_date
            else None
        ),
        "make": vehicle.make or "",
        "model": vehicle.model or "",
        "year": vehicle.year or today.year,
        "vehicle_type": vehicle.vehicle_type or "car",
        "service_history": history_payload,
    }
    fallback = ai_fallbacks.predict_service_fallback(payload)
    ai_result = await ai_client.predict_service(payload) if settings.AI_ENABLED else None
    ai_usable = _valid_ai_result(ai_result) and str(
        (ai_result or {}).get("model") or ""
    ).lower() != "rule-based-fallback"
    source = "ai" if ai_usable else "rule_fallback"
    result = ai_result if source == "ai" else fallback

    interval_km = max(_coerce_int(fallback.get("interval_km"), 20000), 1)
    interval_months = max(_coerce_int(fallback.get("interval_months"), 12), 1)
    next_due_km = max(
        _coerce_int(result.get("next_due_km"), fallback["next_due_km"]), 0
    )
    next_due_date = (
        _coerce_date(result.get("next_due_date"))
        or _coerce_date(fallback.get("next_due_date"))
        or today
    )
    due_in_km = max(
        _coerce_int(result.get("due_in_km"), max(next_due_km - odo, 0)), 0
    )
    due_in_days = max(
        _coerce_int(result.get("due_in_days"), (next_due_date - today).days), 0
    )
    confidence = _coerce_conf(
        result.get("confidence"), _coerce_conf(fallback.get("confidence"), 0.6)
    )

    basis = _service_basis(
        service_type,
        odo=odo,
        today=today,
        interval_km=interval_km,
        interval_months=interval_months,
        make=(vehicle.make or "").strip(),
        last_same=last_same,
        history=history,
        next_due_km=next_due_km,
        next_due_date=next_due_date,
        due_in_km=due_in_km,
        due_in_days=due_in_days,
    )
    label = _label(service_type)
    rationale = (
        f"{label.title()} service is estimated due at {next_due_km:,} km or "
        f"{next_due_date.isoformat()} ({due_in_km:,} km / {due_in_days} days). "
        "Heuristic estimate based on mileage, time and service history."
    )
    return ServicePlanSuggestion(
        service_type=service_type,
        priority="normal",
        next_due_km=next_due_km,
        next_due_date=next_due_date,
        due_in_km=due_in_km,
        due_in_days=due_in_days,
        confidence=confidence,
        confidence_basis="heuristic",
        source=source,
        rationale=rationale,
        basis=basis,
    )


def _diagnostic_suggestion(
    diagnostic: Diagnostic, odo: int, today: date
) -> ServicePlanSuggestion:
    severity = str(diagnostic.severity or "unknown").strip().lower()
    safety = severity in _SAFETY_SEVERITIES
    if safety:
        rationale = (
            f"Open {severity}-severity diagnostic requires inspection and repair "
            "by a qualified technician. This information is informational and "
            "does not replace professional inspection."
        )
        explanation = (
            f"Open {severity}-severity diagnostic on file "
            f"(reference {diagnostic.id}); arrange qualified inspection and repair."
        )
        confidence = 0.9 if severity == "critical" else 0.85
    else:
        rationale = (
            f"Open {severity}-severity diagnostic recorded for follow-up inspection "
            "by a qualified technician. This information is informational and "
            "does not replace professional inspection."
        )
        explanation = (
            f"Open {severity}-severity diagnostic on file "
            f"(reference {diagnostic.id}); informational follow-up inspection."
        )
        confidence = 0.6 if severity == "medium" else 0.5
    return ServicePlanSuggestion(
        service_type=DIAGNOSTIC_SERVICE_TYPE,
        priority="safety" if safety else "normal",
        next_due_km=odo,
        next_due_date=today,
        due_in_km=0,
        due_in_days=0,
        confidence=confidence,
        confidence_basis="heuristic",
        source="rule_fallback",
        rationale=rationale,
        basis=[
            PlanBasisItem(
                signal="diagnostic",
                explanation=explanation,
                value=severity,
            )
        ],
        diagnostic_refs=[DiagnosticRef(id=diagnostic.id, severity=severity)],
    )


async def build_service_plan(
    db: AsyncSession, vehicle: Vehicle
) -> ServicePlanResponse:
    today = date.today()
    odo = int(vehicle.odometer_km or 0)
    history = list(await list_completed_services(db, vehicle.id))
    history_payload = _history_payload(history)
    diagnostics = list(
        (await db.scalars(
            select(Diagnostic)
            .where(
                Diagnostic.vehicle_id == vehicle.id,
                Diagnostic.status == "open",
            )
            .order_by(Diagnostic.created_at)
        )).all()
    )

    suggestions: list[ServicePlanSuggestion] = []
    for service_type in PLAN_SERVICE_TYPES:
        suggestions.append(
            await _build_service_suggestion(
                vehicle, service_type, history, history_payload, odo, today
            )
        )
    for diagnostic in diagnostics:
        suggestions.append(_diagnostic_suggestion(diagnostic, odo, today))

    return ServicePlanResponse(
        vehicle_id=vehicle.id,
        generated_at=datetime.now(timezone.utc),
        odometer_km=odo,
        plan_version=PLAN_VERSION,
        suggestions=suggestions,
    )
