"""Shared TCO / spend analytics calculation.

Used by the /analytics route and the insights-pack aggregation so both always
return identical numbers (AUT-405 Phase 0).
"""

from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.fuel import FuelLog
from app.models.mod import Modification
from app.models.service import ServiceRecord
from app.schemas.analytics import (
    AnalyticsResponse,
    CostForecast,
    HouseholdDashboardResponse,
    MonthlySpend,
    SpendSummary,
)


async def load_vehicle_tco_rows(db: AsyncSession, vehicle_id: str) -> tuple[list, list, list, list]:
    """Load the fuel/service/mod rows used by TCO in one pass."""
    fuel = list((await db.scalars(
        select(FuelLog).where(FuelLog.vehicle_id == vehicle_id).order_by(FuelLog.fill_date)
    )).all())
    services = list((await db.scalars(
        # Only completed services count towards spend / TCO / cost-per-km.
        select(ServiceRecord).where(
            ServiceRecord.vehicle_id == vehicle_id,
            ServiceRecord.status == "completed",
        )
    )).all())
    scheduled = list((await db.scalars(
        select(ServiceRecord).where(
            ServiceRecord.vehicle_id == vehicle_id,
            ServiceRecord.status == "scheduled",
        ).order_by(ServiceRecord.service_date)
    )).all())
    mods = list((await db.scalars(
        select(Modification).where(Modification.vehicle_id == vehicle_id)
    )).all())
    return fuel, services, scheduled, mods


async def compute_analytics(db: AsyncSession, vehicle_id: str) -> AnalyticsResponse:
    return compute_analytics_from_rows(*(await load_vehicle_tco_rows(db, vehicle_id)))


def compute_analytics_from_rows(
    fuel: list, services: list, scheduled: list, mods: list
) -> AnalyticsResponse:
    fuel_total = sum(f.total_cost for f in fuel)
    service_total = sum(s.cost for s in services)
    mod_total = sum(m.cost for m in mods)
    tco = fuel_total + service_total + mod_total

    total_km = 0.0
    if len(fuel) >= 2:
        total_km = max(fuel[-1].odometer_km - fuel[0].odometer_km, 0)

    monthly: dict[str, dict] = defaultdict(lambda: {"fuel": 0.0, "service": 0.0, "mod": 0.0})
    for f in fuel:
        monthly[f.fill_date.strftime("%Y-%m")]["fuel"] += f.total_cost
    for s in services:
        monthly[s.service_date.strftime("%Y-%m")]["service"] += s.cost
    for m in mods:
        if m.install_date:
            monthly[m.install_date.strftime("%Y-%m")]["mod"] += m.cost

    monthly_list = [
        MonthlySpend(month=k, **v) for k, v in sorted(monthly.items())
    ]

    # Simple forecast: average monthly spend over tracked months x 12
    n_months = max(len(monthly), 1)
    avg_monthly = (fuel_total + service_total + mod_total) / n_months
    forecast = CostForecast(
        next_12_months=round(avg_monthly * 12, 2),
        predicted_services=_predicted_services(scheduled),
        confidence=0.7,
        basis=f"Average of {n_months} tracked month(s)",
    )

    insights = _insights(fuel, services, mods, tco, total_km)

    return AnalyticsResponse(
        summary=SpendSummary(
            fuel_total=round(fuel_total, 2),
            service_total=round(service_total, 2),
            mod_total=round(mod_total, 2),
            parts_total=round(sum(s.cost for s in services) * 0.4, 2),
            total_cost_of_ownership=round(tco, 2),
            cost_per_km=round(tco / total_km, 4) if total_km > 0 else None,
            total_km_tracked=round(total_km, 1),
            count_fuel=len(fuel),
            count_services=len(services),
            count_mods=len(mods),
        ),
        monthly=monthly_list,
        forecast=forecast,
        insights=insights,
    )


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


async def compute_household_analytics(
    db: AsyncSession, vehicle_ids: list[str]
) -> HouseholdDashboardResponse:
    """Aggregate TCO/fuel/service/mod totals across a household's vehicles.

    Dashboard totals equal the sum of per-vehicle analytics (all-time) for the
    same vehicle set, so the household view is exactly the fleet roll-up and
    matches ``GET /vehicles/{id}/analytics`` summed across vehicles.
    """
    totals = {
        "fuel_total": 0.0,
        "service_total": 0.0,
        "mod_total": 0.0,
        "parts_total": 0.0,
        "total_cost_of_ownership": 0.0,
        "total_km_tracked": 0.0,
        "count_fuel": 0,
        "count_services": 0,
        "count_mods": 0,
    }
    monthly: dict[str, dict] = {}

    for vehicle_id in vehicle_ids:
        data = await compute_analytics(db, vehicle_id)
        s = data.summary
        totals["fuel_total"] += s.fuel_total
        totals["service_total"] += s.service_total
        totals["mod_total"] += s.mod_total
        totals["parts_total"] += s.parts_total
        totals["total_cost_of_ownership"] += s.total_cost_of_ownership
        totals["total_km_tracked"] += s.total_km_tracked or 0.0
        totals["count_fuel"] += s.count_fuel
        totals["count_services"] += s.count_services
        totals["count_mods"] += s.count_mods
        for bucket in data.monthly:
            m = monthly.setdefault(
                bucket.month, {"fuel": 0.0, "service": 0.0, "mod": 0.0}
            )
            m["fuel"] += bucket.fuel
            m["service"] += bucket.service
            m["mod"] += bucket.mod

    monthly_list = [
        MonthlySpend(month=k, **v) for k, v in sorted(monthly.items())
    ]

    total_km = totals["total_km_tracked"]
    tco = totals["total_cost_of_ownership"]

    return HouseholdDashboardResponse(
        totals=SpendSummary(
            fuel_total=round(totals["fuel_total"], 2),
            service_total=round(totals["service_total"], 2),
            mod_total=round(totals["mod_total"], 2),
            parts_total=round(totals["parts_total"], 2),
            total_cost_of_ownership=round(tco, 2),
            cost_per_km=round(tco / total_km, 4) if total_km > 0 else None,
            total_km_tracked=round(total_km, 1),
            count_fuel=totals["count_fuel"],
            count_services=totals["count_services"],
            count_mods=totals["count_mods"],
        ),
        monthly=monthly_list,
        vehicle_count=len(vehicle_ids),
    )
