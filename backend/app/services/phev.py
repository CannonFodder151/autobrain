"""PHEV dual-source tracking service (AUT-459).

Combines charge sessions (charge_sessions) and fuel fills (fuel_logs) — plus
completed logbook trips for the timeline — into combined efficiency/cost
metrics, a unified timeline, deterministic-first mode-switch recommendations
with optional AI enhancement, and a dual-source CSV export.

The pure helpers (compute_metrics, build_timeline, deterministic_recommendations,
build_csv, apply_mode) are synchronous and DB-free so they are cheap to test.
"""

from __future__ import annotations

import csv
import io
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.models.charging import ChargeSession
from app.models.fuel import FuelLog
from app.models.logbook import LogEntry
from app.models.vehicle import PowertrainType, Vehicle
from app.schemas.phev import (
    PhevMetricsOut,
    PhevRecommendation,
    PhevRecommendationsOut,
    PhevTimelineEventOut,
    PhevTimelineOut,
)
from app.services.ai_client import run_advisor_ai

logger = get_logger(__name__)

DEFAULT_ELECTRICITY_PRICE_PER_KWH = 0.30
DEFAULT_FUEL_PRICE_PER_LITRE = 1.90

CSV_HEADER = [
    "record_type",
    "source",
    "date",
    "odometer_km",
    "distance_km",
    "litres",
    "kwh",
    "unit_price",
    "total_cost",
    "l_per_100km",
    "kwh_per_100km",
    "km_per_kwh",
    "cost_per_km",
    "cost_per_100km",
    "notes",
]


def _avg_price(total_cost: float, quantity: float, fallback: float) -> float:
    if quantity and quantity > 0 and total_cost and total_cost > 0:
        return round(total_cost / quantity, 4)
    return fallback


def compute_metrics(
    vehicle_id: str,
    powertrain: str,
    fuel_logs: list,
    charge_sessions: list,
    *,
    period_days: int | None = None,
    electricity_price_per_kwh: float | None = None,
    fuel_price_per_litre: float | None = None,
) -> PhevMetricsOut:
    """Pure combined metrics from fuel logs and charge sessions.

    Distance per source comes from the chained ``distance_km`` fields; sources
    are treated as complementary (a PHEV driver logs both streams).
    """
    fuel_litres = round(sum(float(getattr(f, "litres", 0) or 0) for f in fuel_logs), 2)
    fuel_logged_cost = sum(float(getattr(f, "total_cost", 0) or 0) for f in fuel_logs)
    ice_km = round(sum(float(getattr(f, "distance_km", 0) or 0) for f in fuel_logs), 2)

    charge_kwh = round(sum(float(getattr(c, "kwh", 0) or 0) for c in charge_sessions), 2)
    charge_logged_cost = sum(float(getattr(c, "total_cost", 0) or 0) for c in charge_sessions)
    ev_km = round(
        sum(float(getattr(c, "distance_km", 0) or 0) for c in charge_sessions), 2
    )

    elec_price = (
        float(electricity_price_per_kwh)
        if electricity_price_per_kwh is not None
        else _avg_price(charge_logged_cost, charge_kwh, DEFAULT_ELECTRICITY_PRICE_PER_KWH)
    )
    fuel_price = (
        float(fuel_price_per_litre)
        if fuel_price_per_litre is not None
        else _avg_price(fuel_logged_cost, fuel_litres, DEFAULT_FUEL_PRICE_PER_LITRE)
    )

    if electricity_price_per_kwh is not None or charge_logged_cost <= 0:
        electricity_cost = round(charge_kwh * elec_price, 2)
    else:
        electricity_cost = round(charge_logged_cost, 2)

    if fuel_price_per_litre is not None or fuel_logged_cost <= 0:
        fuel_cost = round(fuel_litres * fuel_price, 2)
    else:
        fuel_cost = round(fuel_logged_cost, 2)

    total_km = round(ev_km + ice_km, 2)
    total_cost = round(fuel_cost + electricity_cost, 2)

    l_per_100km = round(fuel_litres / ice_km * 100, 2) if ice_km > 0 else None
    kwh_per_100km = round(charge_kwh / ev_km * 100, 2) if ev_km > 0 else None
    cost_per_km = round(total_cost / total_km, 4) if total_km > 0 else None
    cost_per_100km = round(cost_per_km * 100, 2) if cost_per_km is not None else None

    ev_cost_per_km = round(electricity_cost / ev_km, 4) if ev_km > 0 else None
    fuel_cost_per_km = round(fuel_cost / ice_km, 4) if ice_km > 0 else None

    return PhevMetricsOut(
        vehicle_id=vehicle_id,
        powertrain=powertrain,
        period_days=period_days,
        kwh_per_100km=kwh_per_100km,
        l_per_100km=l_per_100km,
        cost_per_100km=cost_per_100km,
        cost_per_km=cost_per_km,
        ev_cost_per_km=ev_cost_per_km,
        fuel_cost_per_km=fuel_cost_per_km,
        ev_cost_per_100km=round(ev_cost_per_km * 100, 2) if ev_cost_per_km is not None else None,
        fuel_cost_per_100km=round(fuel_cost_per_km * 100, 2) if fuel_cost_per_km is not None else None,
        total_km=total_km,
        ev_km=ev_km,
        ice_km=ice_km,
        ev_ratio=round(ev_km / total_km, 3) if total_km > 0 else 0.0,
        fuel_litres=fuel_litres,
        charge_kwh=charge_kwh,
        fuel_cost=fuel_cost,
        electricity_cost=electricity_cost,
        total_cost=total_cost,
        electricity_price_per_kwh=round(elec_price, 4),
        fuel_price_per_litre=round(fuel_price, 4),
        fuel_events=len(fuel_logs),
        charge_events=len(charge_sessions),
    )


def _as_date(value) -> date | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    return value


def build_timeline(
    vehicle_id: str,
    fuel_logs: list,
    charge_sessions: list,
    trips: list | None = None,
) -> PhevTimelineOut:
    """Merge fuel fills, charge sessions and completed trips chronologically."""
    events: list[PhevTimelineEventOut] = []
    for f in fuel_logs:
        events.append(
            PhevTimelineEventOut(
                id=f.id,
                event_type="fuel",
                title=f"Fuel {f.litres:.1f}L @ {f.odometer_km:,} km",
                occurred_on=f.fill_date,
                odometer_km=f.odometer_km,
                amount=f.total_cost,
                source_id=f.id,
                litres=f.litres,
                distance_km=f.distance_km,
                l_per_100km=f.l_per_100km,
                cost_per_km=f.cost_per_km,
                notes=f.notes,
            )
        )
    for c in charge_sessions:
        events.append(
            PhevTimelineEventOut(
                id=c.id,
                event_type="charge",
                title=f"Charge {c.kwh:.1f} kWh @ {c.odometer_km:,} km",
                occurred_on=c.charge_date,
                odometer_km=c.odometer_km,
                amount=c.total_cost,
                source_id=c.id,
                kwh=c.kwh,
                distance_km=c.distance_km,
                km_per_kwh=c.km_per_kwh,
                cost_per_km=c.cost_per_km,
                notes=c.notes,
            )
        )
    for t in trips or []:
        when = _as_date(getattr(t, "started_at", None))
        events.append(
            PhevTimelineEventOut(
                id=t.id,
                event_type="trip",
                title=f"Trip {t.distance_km:.1f} km"
                if t.distance_km is not None
                else "Trip",
                occurred_on=when,
                odometer_km=getattr(t, "end_odometer_km", None),
                amount=None,
                source_id=t.id,
                distance_km=t.distance_km,
                ev_distance_km=getattr(t, "ev_distance_km", None),
                ice_distance_km=getattr(t, "ice_distance_km", None),
                charge_added_kwh=getattr(t, "charge_added_kwh", None),
                notes=getattr(t, "reason", None),
            )
        )
    # Newest first; stable id tie-breaker for deterministic output.
    events.sort(key=lambda e: (e.occurred_on or date.min, e.id), reverse=True)
    return PhevTimelineOut(vehicle_id=vehicle_id, events=events)


def deterministic_recommendations(metrics: dict) -> list[dict]:
    """Rule-based mode-switch recommendations from combined metrics."""
    ev_ckm = metrics.get("ev_cost_per_km")
    fuel_ckm = metrics.get("fuel_cost_per_km")
    recs: list[dict] = []
    if ev_ckm is not None and fuel_ckm is not None:
        if ev_ckm < fuel_ckm:
            saving = round((fuel_ckm - ev_ckm) * 100, 2)
            recs.append(
                {
                    "type": "mode_switch",
                    "title": "Use EV mode where possible",
                    "detail": (
                        f"Electric running costs ${ev_ckm:.3f}/km vs "
                        f"${fuel_ckm:.3f}/km on fuel. Prefer EV for daily "
                        f"trips, saving about ${saving:.2f} per 100 km."
                    ),
                    "priority": "high" if saving >= 5 else "medium",
                    "recommended_mode": "EV",
                    "estimated_savings_per_100km": saving,
                }
            )
        elif fuel_ckm < ev_ckm:
            saving = round((ev_ckm - fuel_ckm) * 100, 2)
            recs.append(
                {
                    "type": "mode_switch",
                    "title": "Fuel is cheaper right now",
                    "detail": (
                        f"Fuel costs ${fuel_ckm:.3f}/km vs ${ev_ckm:.3f}/km on "
                        f"electricity. Prefer hybrid/ICE on long trips until "
                        f"charging is cheaper, saving about ${saving:.2f} per 100 km."
                    ),
                    "priority": "high" if saving >= 5 else "medium",
                    "recommended_mode": "ICE",
                    "estimated_savings_per_100km": saving,
                }
            )
        else:
            recs.append(
                {
                    "type": "mode_switch",
                    "title": "EV and fuel cost the same per km",
                    "detail": "Choose whichever mode suits the trip; running cost is equivalent.",
                    "priority": "low",
                    "recommended_mode": None,
                    "estimated_savings_per_100km": 0.0,
                }
            )
    elif ev_ckm is not None:
        recs.append(
            {
                "type": "info",
                "title": "Add fuel records for a full comparison",
                "detail": "Charge sessions are tracked; log fuel fills to compare mode costs.",
                "priority": "low",
                "recommended_mode": None,
                "estimated_savings_per_100km": None,
            }
        )
    elif fuel_ckm is not None:
        recs.append(
            {
                "type": "info",
                "title": "Add charge sessions for a full comparison",
                "detail": "Fuel fills are tracked; log charging to compare mode costs.",
                "priority": "low",
                "recommended_mode": None,
                "estimated_savings_per_100km": None,
            }
        )
    else:
        recs.append(
            {
                "type": "info",
                "title": "Track both energy sources",
                "detail": (
                    "Log at least two full charges and two full fill-ups to unlock "
                    "combined PHEV efficiency and mode-switch recommendations."
                ),
                "priority": "low",
                "recommended_mode": None,
                "estimated_savings_per_100km": None,
            }
        )
    return recs


async def ai_recommendations(vehicle_id: str, metrics: PhevMetricsOut, base: list[dict]) -> tuple[str, list[dict]]:
    """Call the AI gateway for enhanced recommendations; never raise."""
    modules = {
        "question": "Recommend EV vs fuel mode switches for this PHEV based on costs.",
        "metrics": metrics.model_dump(),
    }
    try:
        result = await run_advisor_ai(vehicle_id, modules)
    except Exception as exc:  # graceful fallback on any AI failure
        logger.warning("phev_ai_recommendations_failed", error=str(exc))
        return "deterministic", base

    if not isinstance(result, dict):
        return "deterministic", base

    raw = result.get("recommendations") or result.get("insights")
    if isinstance(raw, dict):
        raw = [raw]
    if not isinstance(raw, list) or not raw:
        return "deterministic", base

    ai_items: list[dict] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        title = item.get("title")
        detail = item.get("detail") or item.get("description")
        if not title or not detail:
            continue
        ai_items.append(
            {
                "type": item.get("type") if item.get("type") in ("mode_switch", "savings", "info", "alert") else "mode_switch",
                "title": str(title)[:200],
                "detail": str(detail)[:1000],
                "priority": item.get("priority") if item.get("priority") in ("low", "medium", "high") else "medium",
                "recommended_mode": item.get("recommended_mode"),
                "estimated_savings_per_100km": item.get("estimated_savings_per_100km"),
            }
        )
    if not ai_items:
        return "deterministic", base

    # AI enhanced output first, keep deterministic ones not duplicated by title.
    seen = {r["title"].strip().lower() for r in ai_items}
    merged = ai_items + [r for r in base if r["title"].strip().lower() not in seen]
    return "ai", merged


def build_csv(fuel_logs: list, charge_sessions: list, metrics: PhevMetricsOut) -> bytes:
    """Dual-source CSV: per-event rows plus fuel/charge/combined summaries."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(CSV_HEADER)

    combined_events = [
        (f.fill_date, "fuel", f) for f in fuel_logs
    ] + [(c.charge_date, "charge", c) for c in charge_sessions]
    combined_events.sort(key=lambda row: row[0] or date.min)

    for when, source, row in combined_events:
        if source == "fuel":
            cost_per_km = row.cost_per_km
            writer.writerow(
                [
                    "event",
                    "fuel",
                    when,
                    row.odometer_km,
                    row.distance_km,
                    row.litres,
                    0,
                    row.price_per_litre,
                    row.total_cost,
                    row.l_per_100km,
                    "",
                    "",
                    cost_per_km,
                    round(cost_per_km * 100, 2) if cost_per_km is not None else "",
                    row.notes or "",
                ]
            )
        else:
            cost_per_km = row.cost_per_km
            writer.writerow(
                [
                    "event",
                    "charge",
                    when,
                    row.odometer_km,
                    row.distance_km,
                    0,
                    row.kwh,
                    row.price_per_kwh,
                    row.total_cost,
                    "",
                    round(row.kwh / row.distance_km * 100, 2)
                    if row.distance_km
                    else "",
                    row.km_per_kwh,
                    cost_per_km,
                    round(cost_per_km * 100, 2) if cost_per_km is not None else "",
                    row.notes or "",
                ]
            )

    # Summary rows: one per source + combined unified metrics.
    for source, quantity_col, quantity, total_cost, eff_col, eff_value, dist, cp100 in [
        (
            "fuel",
            "litres",
            metrics.fuel_litres,
            metrics.fuel_cost,
            "l_per_100km",
            metrics.l_per_100km,
            metrics.ice_km,
            metrics.fuel_cost_per_100km,
        ),
        (
            "charge",
            "kwh",
            metrics.charge_kwh,
            metrics.electricity_cost,
            "kwh_per_100km",
            metrics.kwh_per_100km,
            metrics.ev_km,
            metrics.ev_cost_per_100km,
        ),
    ]:
        row = [""] * len(CSV_HEADER)
        row[0] = "summary"
        row[1] = source
        row[4] = dist
        row[CSV_HEADER.index(quantity_col)] = quantity
        row[8] = total_cost
        row[CSV_HEADER.index(eff_col)] = eff_value if eff_value is not None else ""
        row[13] = cp100 if cp100 is not None else ""
        writer.writerow(row)

    combined = [""] * len(CSV_HEADER)
    combined[0] = "summary"
    combined[1] = "combined"
    combined[4] = metrics.total_km
    combined[8] = metrics.total_cost
    combined[13] = metrics.cost_per_100km if metrics.cost_per_100km is not None else ""
    writer.writerow(combined)

    return b"\xef\xbb\xbf" + buf.getvalue().encode("utf-8")


async def _fetch_fuel_logs(db: AsyncSession, vehicle_id: str, start: date | None, end: date | None) -> list:
    stmt = select(FuelLog).where(FuelLog.vehicle_id == vehicle_id).order_by(FuelLog.fill_date.asc())
    if start:
        stmt = stmt.where(FuelLog.fill_date >= start)
    if end:
        stmt = stmt.where(FuelLog.fill_date <= end)
    return list((await db.scalars(stmt)).all())


async def _fetch_charge_sessions(db: AsyncSession, vehicle_id: str, start: date | None, end: date | None) -> list:
    stmt = (
        select(ChargeSession)
        .where(ChargeSession.vehicle_id == vehicle_id)
        .order_by(ChargeSession.charge_date.asc())
    )
    if start:
        stmt = stmt.where(ChargeSession.charge_date >= start)
    if end:
        stmt = stmt.where(ChargeSession.charge_date <= end)
    return list((await db.scalars(stmt)).all())


async def _fetch_trips(db: AsyncSession, vehicle_id: str, start: date | None, end: date | None) -> list:
    stmt = (
        select(LogEntry)
        .where(LogEntry.vehicle_id == vehicle_id)
        .where(LogEntry.status == "completed")
        .where(LogEntry.distance_km.isnot(None))
        .order_by(LogEntry.started_at.asc())
    )
    if start:
        stmt = stmt.where(LogEntry.started_at >= datetime.combine(start, datetime.min.time()))
    if end:
        stmt = stmt.where(LogEntry.started_at <= datetime.combine(end, datetime.max.time()))
    return list((await db.scalars(stmt)).all())


async def compute_phev_metrics(
    db: AsyncSession,
    vehicle_id: str,
    *,
    period_days: int | None = 365,
    electricity_price_per_kwh: float | None = None,
    fuel_price_per_litre: float | None = None,
) -> PhevMetricsOut:
    vehicle = await db.get(Vehicle, vehicle_id)
    powertrain = vehicle.powertrain if vehicle else PowertrainType.ICE.value
    start = end = None
    if period_days is not None:
        end = datetime.now(timezone.utc).date()
        start = end - timedelta(days=period_days)
    fuel_logs = await _fetch_fuel_logs(db, vehicle_id, start, end)
    charge_sessions = await _fetch_charge_sessions(db, vehicle_id, start, end)
    return compute_metrics(
        vehicle_id,
        powertrain,
        fuel_logs,
        charge_sessions,
        period_days=period_days,
        electricity_price_per_kwh=electricity_price_per_kwh,
        fuel_price_per_litre=fuel_price_per_litre,
    )


async def compute_phev_timeline(db: AsyncSession, vehicle_id: str) -> PhevTimelineOut:
    fuel_logs = await _fetch_fuel_logs(db, vehicle_id, None, None)
    charge_sessions = await _fetch_charge_sessions(db, vehicle_id, None, None)
    trips = await _fetch_trips(db, vehicle_id, None, None)
    return build_timeline(vehicle_id, fuel_logs, charge_sessions, trips)


async def compute_phev_recommendations(
    db: AsyncSession,
    vehicle_id: str,
    *,
    electricity_price_per_kwh: float | None = None,
    fuel_price_per_litre: float | None = None,
) -> PhevRecommendationsOut:
    metrics = await compute_phev_metrics(
        db,
        vehicle_id,
        period_days=365,
        electricity_price_per_kwh=electricity_price_per_kwh,
        fuel_price_per_litre=fuel_price_per_litre,
    )
    base = deterministic_recommendations(metrics.model_dump())
    source, recs = await ai_recommendations(vehicle_id, metrics, base)
    return PhevRecommendationsOut(
        vehicle_id=vehicle_id,
        source=source,
        recommendations=[PhevRecommendation(**r) for r in recs],
        metrics=metrics,
    )


def _fy_window(fy: int | None) -> tuple[date | None, date | None]:
    if not fy:
        return None, None
    return date(fy - 1, 7, 1), date(fy, 6, 30)


async def build_export_csv(
    db: AsyncSession,
    vehicle_id: str,
    *,
    fy: int | None = None,
    electricity_price_per_kwh: float | None = None,
    fuel_price_per_litre: float | None = None,
) -> tuple[str, bytes]:
    vehicle = await db.get(Vehicle, vehicle_id)
    powertrain = vehicle.powertrain if vehicle else PowertrainType.ICE.value
    start, end = _fy_window(fy)
    fuel_logs = await _fetch_fuel_logs(db, vehicle_id, start, end)
    charge_sessions = await _fetch_charge_sessions(db, vehicle_id, start, end)
    metrics = compute_metrics(
        vehicle_id,
        powertrain,
        fuel_logs,
        charge_sessions,
        period_days=None,
        electricity_price_per_kwh=electricity_price_per_kwh,
        fuel_price_per_litre=fuel_price_per_litre,
    )
    label = f"FY{fy - 1}-{fy}" if fy else "all-time"
    filename = f"phev-{vehicle_id[:8]}-{label}.csv"
    return filename, build_csv(fuel_logs, charge_sessions, metrics)
