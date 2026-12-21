"""Shared analytics service (AUT-404 A9).

Single source of truth for per-vehicle and household fuel/service/mod spend.
Used by both ``GET /vehicles/{id}/analytics`` and ``GET /households/{id}/dashboard``.

Raw sums are computed as floats; callers round emitted fields to 2 dp
(half-up). Optional inclusive ``from``/``to`` (``YYYY-MM-DD``) filters each
series; omitted params keep the existing all-time behaviour unchanged
(regression-safe).

Range rules (A9):
- FuelLog.fill_date, ServiceRecord.service_date (completed only),
  Modification.install_date.
- Rows with a null date are excluded from ranged totals and monthly buckets.
- All-time retains existing behaviour: mods with a null install_date count in
  the mod total, not in monthly.
"""

from decimal import Decimal, ROUND_HALF_UP
from datetime import date

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.fuel import FuelLog
from app.models.mod import Modification
from app.models.service import ServiceRecord


def _round2(value: float | None) -> float:
    return float(
        (Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    )


def _in_range(value: date | None, from_date: date | None, to_date: date | None) -> bool:
    if value is None:
        return False
    if from_date is not None and value < from_date:
        return False
    if to_date is not None and value > to_date:
        return False
    return True


async def compute_vehicle_analytics(
    db: AsyncSession,
    vehicle_id: str,
    from_date: date | None = None,
    to_date: date | None = None,
) -> dict:
    """Raw analytics for one vehicle.

    Returns raw (unrounded) floats plus monthly buckets keyed ``YYYY-MM``.
    """
    ranged = from_date is not None or to_date is not None

    # --- Fuel ---
    fuel_stmt = select(FuelLog).where(FuelLog.vehicle_id == vehicle_id)
    if ranged:
        fuel_stmt = fuel_stmt.where(
            and_(FuelLog.fill_date.is_not(None), FuelLog.fill_date >= from_date, FuelLog.fill_date <= to_date)  # type: ignore[arg-type]
        )
    fuel = list((await db.scalars(fuel_stmt.order_by(FuelLog.fill_date))).all())
    fuel_total = sum(float(f.total_cost or 0) for f in fuel)

    # --- Services: completed only ---
    svc_stmt = select(ServiceRecord).where(
        ServiceRecord.vehicle_id == vehicle_id, ServiceRecord.status == "completed"
    )
    if ranged:
        svc_stmt = svc_stmt.where(
            and_(ServiceRecord.service_date.is_not(None), ServiceRecord.service_date >= from_date, ServiceRecord.service_date <= to_date)  # type: ignore[arg-type]
        )
    services = list((await db.scalars(svc_stmt.order_by(ServiceRecord.service_date))).all())
    service_total = sum(float(s.cost or 0) for s in services)

    # --- Modifications ---
    mod_stmt = select(Modification).where(Modification.vehicle_id == vehicle_id)
    if ranged:
        mod_stmt = mod_stmt.where(
            and_(Modification.install_date.is_not(None), Modification.install_date >= from_date, Modification.install_date <= to_date)  # type: ignore[arg-type]
        )
    mods = list((await db.scalars(mod_stmt.order_by(Modification.install_date))).all())
    mod_total = sum(float(m.cost or 0) for m in mods)

    # --- Total km (from fuel odometer spread) ---
    total_km = 0.0
    if len(fuel) >= 2:
        first = fuel[0].odometer_km or 0
        last = fuel[-1].odometer_km or 0
        total_km = max(float(last - first), 0.0)

    # --- Monthly buckets ---
    monthly: dict[str, dict] = {}
    for f in fuel:
        if f.fill_date:
            key = f.fill_date.strftime("%Y-%m")
            monthly.setdefault(key, {"fuel": 0.0, "service": 0.0, "mod": 0.0})["fuel"] += float(f.total_cost or 0)
    for s in services:
        if s.service_date:
            key = s.service_date.strftime("%Y-%m")
            monthly.setdefault(key, {"fuel": 0.0, "service": 0.0, "mod": 0.0})["service"] += float(s.cost or 0)
    for m in mods:
        if m.install_date:
            key = m.install_date.strftime("%Y-%m")
            monthly.setdefault(key, {"fuel": 0.0, "service": 0.0, "mod": 0.0})["mod"] += float(m.cost or 0)

    monthly_list = [
        {"month": k, "fuel": v["fuel"], "service": v["service"], "mod": v["mod"]}
        for k, v in sorted(monthly.items())
    ]

    return {
        "fuel_total": fuel_total,
        "service_total": service_total,
        "mod_total": mod_total,
        "tco": fuel_total + service_total + mod_total,
        "total_km": total_km,
        "monthly": monthly_list,
        "count_fuel": len(fuel),
        "count_services": len(services),
        "count_mods": len(mods),
    }


async def compute_household_analytics(
    db: AsyncSession,
    vehicle_ids: list[str],
    from_date: date | None = None,
    to_date: date | None = None,
) -> dict:
    """Aggregate raw analytics across a household's vehicles."""
    totals = {"fuel": 0.0, "service": 0.0, "mod": 0.0, "tco": 0.0, "total_km": 0.0}
    monthly: dict[str, dict] = {}
    per_vehicle: list[dict] = []

    for vehicle_id in vehicle_ids:
        data = await compute_vehicle_analytics(db, vehicle_id, from_date, to_date)
        totals["fuel"] += data["fuel_total"]
        totals["service"] += data["service_total"]
        totals["mod"] += data["mod_total"]
        totals["tco"] += data["tco"]
        totals["total_km"] += data["total_km"]
        for bucket in data["monthly"]:
            m = monthly.setdefault(bucket["month"], {"fuel": 0.0, "service": 0.0, "mod": 0.0})
            m["fuel"] += bucket["fuel"]
            m["service"] += bucket["service"]
            m["mod"] += bucket["mod"]
        per_vehicle.append(data)

    monthly_list = [
        {"month": k, "fuel": v["fuel"], "service": v["service"], "mod": v["mod"]}
        for k, v in sorted(monthly.items())
    ]

    return {
        "totals": totals,
        "monthly": monthly_list,
        "per_vehicle": per_vehicle,
    }
