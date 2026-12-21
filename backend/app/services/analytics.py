"""Shared analytics service (AUT-404 A9).

Single source of truth for per-vehicle spend / TCO analytics, used by both
the existing per-vehicle endpoint and the household dashboard. Computes raw
float totals; the caller rounds emitted fields. When ``date_from``/``date_to``
are omitted the legacy all-time behaviour is preserved exactly (regression
safe). When provided (inclusive YYYY-MM-DD), rows with null dates are
excluded from ranged totals and monthly buckets.
"""

from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.fuel import FuelLog
from app.models.mod import Modification
from app.models.service import ServiceRecord


def _round2(value: float) -> float:
    return round(float(value), 2)


async def compute_vehicle_analytics(
    db: AsyncSession, vehicle_id: str, date_from: str | None = None, date_to: str | None = None
) -> dict:
    is_ranged = date_from is not None or date_to is not None
    from_d = date.fromisoformat(date_from) if date_from else None
    to_d = date.fromisoformat(date_to) if date_to else None

    def in_range(d: date | None) -> bool:
        if d is None:
            return not is_ranged  # all-time: keep null-dated rows; ranged: drop them
        if from_d is not None and d < from_d:
            return False
        if to_d is not None and d > to_d:
            return False
        return True

    fuel = list(
        (
            await db.scalars(
                select(FuelLog)
                .where(FuelLog.vehicle_id == vehicle_id)
                .order_by(FuelLog.fill_date)
            )
        ).all()
    )
    services = list(
        (
            await db.scalars(
                select(ServiceRecord).where(
                    ServiceRecord.vehicle_id == vehicle_id,
                    ServiceRecord.status == "completed",
                )
            )
        ).all()
    )
    scheduled = list(
        (
            await db.scalars(
                select(ServiceRecord).where(
                    ServiceRecord.vehicle_id == vehicle_id,
                    ServiceRecord.status == "scheduled",
                ).order_by(ServiceRecord.service_date)
            )
        ).all()
    )
    mods = list(
        (await db.scalars(select(Modification).where(Modification.vehicle_id == vehicle_id))).all()
    )

    if is_ranged:
        fuel = [f for f in fuel if in_range(f.fill_date)]
        services = [s for s in services if in_range(s.service_date)]
        mods = [m for m in mods if in_range(m.install_date)]

    fuel_total = sum(f.total_cost for f in fuel)
    service_total = sum(s.cost for s in services)
    mod_total = sum(m.cost for m in mods)
    tco = fuel_total + service_total + mod_total

    total_km = 0.0
    if len(fuel) >= 2:
        total_km = max(fuel[-1].odometer_km - fuel[0].odometer_km, 0)

    monthly: dict[str, dict] = defaultdict(lambda: {"fuel": 0.0, "service": 0.0, "mod": 0.0})
    for f in fuel:
        if f.fill_date:
            monthly[f.fill_date.strftime("%Y-%m")]["fuel"] += f.total_cost
    for s in services:
        if s.service_date:
            monthly[s.service_date.strftime("%Y-%m")]["service"] += s.cost
    for m in mods:
        if m.install_date:
            monthly[m.install_date.strftime("%Y-%m")]["mod"] += m.cost

    monthly_list = [
        {"month": k, "fuel": _round2(v["fuel"]), "service": _round2(v["service"]), "mod": _round2(v["mod"])}
        for k, v in sorted(monthly.items())
    ]

    n_months = max(len(monthly), 1)
    avg_monthly = (fuel_total + service_total + mod_total) / n_months

    return {
        "summary": {
            "fuel_total": _round2(fuel_total),
            "service_total": _round2(service_total),
            "mod_total": _round2(mod_total),
            "parts_total": _round2(service_total * 0.4),
            "total_cost_of_ownership": _round2(tco),
            "cost_per_km": round(tco / total_km, 4) if total_km > 0 else None,
            "total_km_tracked": round(total_km, 1),
            "count_fuel": len(fuel),
            "count_services": len(services),
            "count_mods": len(mods),
        },
        "monthly": monthly_list,
        "forecast": {
            "next_12_months": round(avg_monthly * 12, 2),
            "predicted_services": _predicted_services(scheduled),
            "confidence": 0.7,
            "basis": f"Average of {n_months} tracked month(s)",
        },
        "insights": _insights(fuel, services, mods, tco, total_km),
    }


def _predicted_services(scheduled: list) -> list[dict]:
    out = []
    for s in scheduled:
        out.append({
            "service_type": s.service_type,
            "scheduled_date": str(s.service_date),
            "odometer_km": s.odometer_km,
            "estimated_cost": s.cost,
            "status": s.status,
        })
    return out


def _insights(fuel, services, mods, tco, total_km) -> list[str]:
    out = []
    if fuel:
        eff = [f.l_per_100km for f in fuel if f.l_per_100km]
        if eff:
            avg = sum(eff) / len(eff)
            recent = eff[-3:]
            if recent and sum(recent) / len(recent) > avg * 1.05:
                out.append("Fuel efficiency has dropped recently — check tyre pressure and filters.")
            elif recent and sum(recent) / len(recent) < avg * 0.95:
                out.append("Fuel efficiency is improving. Keep doing what you're doing.")
    if services:
        last = max(services, key=lambda s: s.service_date)
        if last.next_due_km and fuel:
            latest_odo = fuel[-1].odometer_km
            remaining = last.next_due_km - latest_odo
            if remaining < 2000:
                out.append(f"{last.service_type.title()} service due within ~{max(remaining, 0):,} km.")
    if mods and (mod_total := sum(m.cost for m in mods)):
        out.append(f"Modifications total {mod_total:,.0f} — review which add resale value.")
    if total_km > 0:
        out.append(f"Running costs are {tco / total_km:.2f}/km across {total_km:,.0f} km tracked.")
    if not out:
        out.append("Add fuel and service records to unlock AI insights.")
    return out
