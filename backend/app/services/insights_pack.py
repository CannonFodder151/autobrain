"""Ownership Insights Pack aggregation (AUT-405 Phase 0).

Deterministic, read-only assembly of resale readiness, valuation view, TCO and
disclaimer from existing vehicle records. No AI calls and no external fetches
in the request path.
"""

import json
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.diagnostic import Diagnostic
from app.models.market_listing import MarketListingCache
from app.models.user import User
from app.models.valuation import ValuationSnapshot
from app.models.vehicle import Vehicle
from app.services.ai_fallbacks import estimate_value_breakdown
from app.services.tco import compute_analytics_from_rows, load_vehicle_tco_rows

SCHEMA_VERSION = "1.0"

DISCLAIMER = (
    "Estimates are informational only and are not a formal appraisal, "
    "guarantee, or financial advice. Resale readiness is a heuristic based on "
    "logged records, not a mechanical inspection. Market data may be cached or "
    "stale. The 12-month forecast is based on historical averages."
)

SAMPLE_MARKER = "Sample data — not real records"

KNOWN_DRIVER_LABELS: dict[str, tuple[str, str]] = {
    "base_value": ("Base value", "Base value before adjustments."),
    "odometer_adjustment": ("Odometer adjustment", "Adjustment for the recorded odometer reading."),
    "condition_adjustment": ("Condition adjustment", "Adjustment for the reported vehicle condition."),
    "mods_adjustment": ("Modifications adjustment", "Adjustment for documented modifications."),
    "service_history_adjustment": ("Service history adjustment", "Adjustment for documented service history."),
}

SEVERITY_DEDUCTIONS = {"critical": 25, "high": 15, "medium": 8, "low": 3}


def _iso_utc(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def _band(score: int) -> str:
    if score >= 80:
        return "strong"
    if score >= 60:
        return "fair"
    if score >= 40:
        return "developing"
    return "limited"


def compute_readiness(
    services: list,
    fuel: list,
    mods: list,
    diagnostics: list,
    today: date | None = None,
) -> dict:
    """Deterministic 0-100 resale readiness heuristic with pinned rules."""
    today = today or date.today()
    completed = [s for s in services if getattr(s, "status", "completed") == "completed"]
    ordered_fuel = sorted(fuel, key=lambda f: f.fill_date)
    cut_24m = today - timedelta(days=730)
    cut_12m = today - timedelta(days=365)

    recent_services = [s for s in completed if s.service_date >= cut_24m]
    last_service_recent = any(s.service_date >= cut_12m for s in completed)
    if not completed:
        service_points = 0
        service_expl = "No completed service records logged."
    elif len(recent_services) >= 2 and last_service_recent:
        service_points = 40
        service_expl = f"{len(recent_services)} completed services in the last 24 months; last service within 12 months."
    elif len(recent_services) >= 2:
        service_points = 30
        service_expl = f"{len(recent_services)} completed services in the last 24 months; last service over 12 months ago."
    elif len(recent_services) == 1:
        service_points = 20
        service_expl = "1 completed service in the last 24 months."
    else:
        service_points = 10
        service_expl = f"{len(completed)} completed service record(s), all older than 24 months."

    service_factor = {
        "id": "service_history",
        "label": "Service history",
        "points": service_points,
        "max_points": 40,
        "impact": "positive" if service_points == 40 else ("negative" if service_points == 0 else "neutral"),
        "explanation": service_expl,
        "source": "service_records",
    }

    open_diags = [d for d in diagnostics if getattr(d, "status", "open") == "open"]
    if not diagnostics:
        diag_points = 15
        diag_expl = "No diagnostic records logged; neutral score with lower confidence."
    else:
        deduction = sum(
            SEVERITY_DEDUCTIONS.get((getattr(d, "severity", None) or "low").lower(), 3)
            for d in open_diags
        )
        diag_points = max(0, min(25, 25 - deduction))
        diag_expl = (
            f"{len(open_diags)} open diagnostic(s) across {len(diagnostics)} total diagnostic record(s); "
            f"{deduction} point(s) deducted from 25."
        )
    diag_impact = "positive" if diag_points == 25 else ("negative" if diag_points == 0 else "neutral")
    diag_factor = {
        "id": "open_diagnostics",
        "label": "Open diagnostics",
        "points": diag_points,
        "max_points": 25,
        "impact": diag_impact,
        "explanation": diag_expl,
        "source": "diagnostics",
    }

    eff = [f.l_per_100km for f in ordered_fuel if f.l_per_100km is not None]
    if len(eff) < 4:
        fuel_points = 7
        fuel_impact = "neutral"
        fuel_expl = f"Only {len(eff)} fuel log(s) with economy values; need at least 4 for a trend."
    else:
        recent_avg = sum(eff[-3:]) / 3
        earlier_avg = sum(eff[:-3]) / len(eff[:-3])
        if recent_avg <= earlier_avg * 0.95:
            fuel_points = 15
            fuel_impact = "positive"
            fuel_expl = f"Recent economy {recent_avg:.2f} L/100km is improving vs earlier {earlier_avg:.2f} L/100km."
        elif recent_avg >= earlier_avg * 1.05:
            fuel_points = 3
            fuel_impact = "negative"
            fuel_expl = f"Recent economy {recent_avg:.2f} L/100km is worse than earlier {earlier_avg:.2f} L/100km."
        else:
            fuel_points = 10
            fuel_impact = "neutral"
            fuel_expl = f"Recent economy {recent_avg:.2f} L/100km is stable vs earlier {earlier_avg:.2f} L/100km."
    fuel_factor = {
        "id": "fuel_efficiency_trend",
        "label": "Fuel efficiency trend",
        "points": fuel_points,
        "max_points": 15,
        "impact": fuel_impact,
        "explanation": fuel_expl,
        "source": "fuel_logs",
    }

    fuel_with_odo = [f for f in ordered_fuel if getattr(f, "odometer_km", None)]
    doc_points = 5 * sum([
        len(ordered_fuel) >= 1,
        len(fuel_with_odo) >= 2,
        len(mods) >= 1,
        len(completed) >= 1,
    ])
    doc_expl = (
        f"{len(ordered_fuel)} fuel log(s), {len(fuel_with_odo)} with odometer values, "
        f"{len(mods)} documented modification(s), {len(completed)} completed service(s)."
    )
    doc_factor = {
        "id": "documentation_completeness",
        "label": "Documentation completeness",
        "points": doc_points,
        "max_points": 20,
        "impact": "positive" if doc_points == 20 else ("negative" if doc_points == 0 else "neutral"),
        "explanation": doc_expl,
        "source": "modifications",
    }

    factors = [service_factor, diag_factor, fuel_factor, doc_factor]
    score = sum(f["points"] for f in factors)

    if len(completed) >= 2 and len(ordered_fuel) >= 4 and len(diagnostics) >= 1:
        confidence = "high"
    elif len(completed) >= 1 or len(ordered_fuel) >= 2:
        confidence = "medium"
    else:
        confidence = "low"
    basis = (
        f"{len(completed)} completed service(s), {len(ordered_fuel)} fuel log(s), "
        f"{len(diagnostics)} diagnostic row(s), {len(mods)} modification(s)."
    )

    return {
        "score": score,
        "band": _band(score),
        "score_label": "heuristic",
        "confidence": confidence,
        "confidence_basis": basis,
        "factors": factors,
    }


def _drivers_from_factors(raw_factors) -> list[dict]:
    if isinstance(raw_factors, str):
        try:
            parsed = json.loads(raw_factors)
        except (TypeError, ValueError):
            return [{
                "key": "raw_factors",
                "label": "Other valuation factor",
                "value": raw_factors,
                "explanation": "Stored valuation factors could not be parsed as key/value pairs.",
            }]
    else:
        parsed = raw_factors
    if not isinstance(parsed, dict):
        return [{
            "key": "raw_factors",
            "label": "Other valuation factor",
            "value": parsed,
            "explanation": "Stored valuation factors were not a key/value object.",
        }]
    drivers = []
    for key, value in parsed.items():
        known = KNOWN_DRIVER_LABELS.get(key)
        if known:
            label, explanation = known
        else:
            label = "Other valuation factor"
            explanation = f'Additional valuation factor "{key}" supplied by the valuation source.'
        drivers.append({
            "key": key,
            "label": label,
            "value": value,
            "explanation": explanation,
        })
    return drivers


def _fallback_drivers(breakdown: dict) -> list[dict]:
    base = breakdown["base_value"]
    dep = breakdown["depreciation"]
    km_factor = breakdown["km_adjustment"]
    cond_factor = breakdown["condition_adjustment"]
    after_dep = base * dep
    after_km = after_dep * km_factor
    vehicle_label = " ".join(
        str(x) for x in (breakdown.get("make"), breakdown.get("model")) if x
    ) or "vehicle"
    return [
        {
            "key": "base_value",
            "label": "Base value",
            "value": round(base, 2),
            "explanation": f"Base value for {vehicle_label} before adjustments.",
        },
        {
            "key": "age_depreciation",
            "label": "Age depreciation",
            "value": round(after_dep - base, 2),
            "explanation": (
                f"{breakdown['age_years']} year(s) of age at 15% annual depreciation "
                f"(factor {dep:.3f})."
            ),
        },
        {
            "key": "km_adjustment",
            "label": "Kilometre adjustment",
            "value": round(after_km - after_dep, 2),
            "explanation": (
                f"Adjustment for {breakdown['odometer_km']:,} km odometer reading "
                f"(factor {km_factor:.3f})."
            ),
        },
        {
            "key": "condition_adjustment",
            "label": "Condition adjustment",
            "value": round(after_km * cond_factor - after_km, 2),
            "explanation": (
                f"Adjustment for reported condition '{breakdown['condition']}' "
                f"(factor {cond_factor:.2f})."
            ),
        },
    ]


def _parse_recommendations(raw) -> list[str]:
    if isinstance(raw, list):
        return [str(x) for x in raw]
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except (TypeError, ValueError):
            return []
        return [str(x) for x in parsed] if isinstance(parsed, list) else []
    return []


async def _market_freshness(db: AsyncSession, vehicle: Vehicle) -> dict:
    make_l = (vehicle.make or "").strip().lower()
    model_l = (vehicle.model or "").strip().lower()
    row = await db.scalar(
        select(MarketListingCache)
        .where(
            MarketListingCache.make == make_l,
            MarketListingCache.model == model_l,
            MarketListingCache.year == vehicle.year,
        )
        .order_by(MarketListingCache.fetched_at.desc())
        .limit(1)
    )
    if row is None:
        return {
            "source": "unavailable",
            "as_of": None,
            "sample_size": 0,
            "stale": True,
            "note": "Market data unavailable — no cached market sample for this vehicle.",
        }
    fetched = row.fetched_at
    if fetched is not None and fetched.tzinfo is None:
        fetched = fetched.replace(tzinfo=timezone.utc)
    stale = True
    if fetched is not None:
        stale = datetime.now(timezone.utc) - fetched > timedelta(hours=24)
    if row.sample_size <= 0:
        note = "No live market sample available in the cached market data."
    elif stale:
        note = "Cached market data may be stale."
    else:
        note = "Cached market data."
    return {
        "source": row.source,
        "as_of": _iso_utc(row.fetched_at),
        "sample_size": row.sample_size,
        "stale": stale,
        "note": note,
    }


def _sample_readiness() -> dict:
    factors = [
        {
            "id": "service_history",
            "label": "Service history",
            "points": 40,
            "max_points": 40,
            "impact": "positive",
            "explanation": "Sample: 2 completed services in the last 24 months, latest within 12 months.",
            "source": "service_records",
        },
        {
            "id": "open_diagnostics",
            "label": "Open diagnostics",
            "points": 25,
            "max_points": 25,
            "impact": "positive",
            "explanation": "Sample: no open diagnostics recorded.",
            "source": "diagnostics",
        },
        {
            "id": "fuel_efficiency_trend",
            "label": "Fuel efficiency trend",
            "points": 7,
            "max_points": 15,
            "impact": "neutral",
            "explanation": "Sample: not enough sample fuel economy logs for a trend.",
            "source": "fuel_logs",
        },
        {
            "id": "documentation_completeness",
            "label": "Documentation completeness",
            "points": 15,
            "max_points": 20,
            "impact": "neutral",
            "explanation": "Sample: fuel logs, a modification and a service record are documented.",
            "source": "modifications",
        },
    ]
    score = sum(f["points"] for f in factors)
    return {
        "score": score,
        "band": _band(score),
        "score_label": "heuristic",
        "confidence": "medium",
        "confidence_basis": "Sample account — illustrative records only.",
        "factors": factors,
    }


def _sample_valuation(today: date) -> dict:
    factors = {
        "base_value": 28000.0,
        "odometer_adjustment": -3200.0,
        "condition_adjustment": 900.0,
        "mods_adjustment": 1300.0,
        "service_history_adjustment": -1500.0,
        "notes": "Sample valuation shown on the demo account. "
                 "The AI valuation engine runs on real accounts.",
    }
    return {
        "estimated_value": 24500.0,
        "low": 21800.0,
        "high": 27900.0,
        "currency": "AUD",
        "as_of": None,
        "source": "demo_sample",
        "estimate_label": "estimate",
        "confidence": "sample",
        "confidence_basis": "Sample data — not based on real records.",
        "drivers": _drivers_from_factors(factors),
        "recommendations": [
            "Recent full service history adds confidence to the estimate.",
            "Addressing the worn brake pads would lift the value slightly.",
            "Maintain the service log — buyers pay more for documented cars.",
        ],
        "trend": [
            {"date": str(today - timedelta(days=2 * 365)), "value": 21000.0},
            {"date": str(today - timedelta(days=365)), "value": 22500.0},
            {"date": str(today), "value": 24500.0},
        ],
        "trend_status": "sample",
        "trend_note": "Sample trend shown for the demo account only.",
        "market": {
            "source": "sample",
            "as_of": None,
            "sample_size": 0,
            "stale": True,
            "note": "Sample market data — not real listings.",
        },
        "sample": True,
        "sample_marker": SAMPLE_MARKER,
        "disclaimer": DISCLAIMER,
    }


async def _valuation_section(
    db: AsyncSession, vehicle: Vehicle, snapshots: list[ValuationSnapshot]
) -> dict:
    market = await _market_freshness(db, vehicle)
    trend = [
        {"date": str(s.created_at.date()) if s.created_at else None, "value": s.estimated_value}
        for s in snapshots
    ]
    if len(trend) >= 2:
        trend_status = "available"
        trend_note = None
    else:
        trend_status = "insufficient_history"
        trend_note = "At least two saved valuations are needed to show a trend."

    if snapshots:
        latest = snapshots[-1]
        drivers = _drivers_from_factors(latest.factors)
        return {
            "estimated_value": latest.estimated_value,
            "low": latest.low,
            "high": latest.high,
            "currency": latest.currency,
            "as_of": _iso_utc(latest.created_at),
            "source": "valuation_snapshot",
            "estimate_label": "estimate",
            "confidence": "recorded",
            "confidence_basis": "Most recent stored valuation snapshot.",
            "drivers": drivers,
            "recommendations": _parse_recommendations(latest.recommendations),
            "trend": trend,
            "trend_status": trend_status,
            "trend_note": trend_note,
            "market": market,
            "sample": False,
            "disclaimer": DISCLAIMER,
        }

    breakdown = estimate_value_breakdown({
        "make": vehicle.make,
        "model": vehicle.model,
        "year": vehicle.year,
        "odometer_km": vehicle.odometer_km,
        "condition": vehicle.condition,
    })
    return {
        "estimated_value": round(breakdown["estimated_value"]),
        "low": round(breakdown["low"]),
        "high": round(breakdown["high"]),
        "currency": "AUD",
        "as_of": None,
        "source": "rule_fallback",
        "estimate_label": "estimate",
        "confidence": "heuristic",
        "confidence_basis": "Deterministic rule-based fallback; not an AI or market valuation.",
        "drivers": _fallback_drivers(breakdown),
        "recommendations": [],
        "trend": trend,
        "trend_status": trend_status,
        "trend_note": trend_note,
        "market": market,
        "sample": False,
        "disclaimer": DISCLAIMER,
    }


def _vehicle_safe_label(vehicle: Vehicle) -> dict:
    label = " ".join(
        str(x) for x in (vehicle.year, vehicle.make, vehicle.model) if x
    ).strip()
    return {
        "id": vehicle.id,
        "label": label or vehicle.nickname,
        "nickname": vehicle.nickname,
        "make": vehicle.make,
        "model": vehicle.model,
        "year": vehicle.year,
    }


async def build_insights_pack(db: AsyncSession, vehicle: Vehicle, user: User) -> dict:
    now = datetime.now(timezone.utc)
    today = now.date()
    fuel, services, scheduled, mods = await load_vehicle_tco_rows(db, vehicle.id)
    tco_model = compute_analytics_from_rows(fuel, services, scheduled, mods)
    tco = tco_model.model_dump()
    tco["forecast"]["confidence_basis"] = "heuristic"
    tco["forecast_label"] = "estimate"

    if user.role == "demo":
        return {
            "schema_version": SCHEMA_VERSION,
            "generated_at": now.isoformat(),
            "vehicle": _vehicle_safe_label(vehicle),
            "readiness": _sample_readiness(),
            "valuation": _sample_valuation(today),
            "tco": tco,
            "disclaimer": DISCLAIMER,
            "sample": True,
            "sample_marker": SAMPLE_MARKER,
        }

    diagnostics = list((await db.scalars(
        select(Diagnostic).where(Diagnostic.vehicle_id == vehicle.id)
    )).all())
    snapshots = list((await db.scalars(
        select(ValuationSnapshot)
        .where(ValuationSnapshot.vehicle_id == vehicle.id)
        .order_by(ValuationSnapshot.created_at)
    )).all())

    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": now.isoformat(),
        "vehicle": _vehicle_safe_label(vehicle),
        "readiness": compute_readiness(services, fuel, mods, diagnostics, today=today),
        "valuation": await _valuation_section(db, vehicle, snapshots),
        "tco": tco,
        "disclaimer": DISCLAIMER,
        "sample": False,
    }
