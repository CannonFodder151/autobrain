"""Charge-session business logic: efficiency chaining and stats (AUT-459).

Mirrors app.services.fuel so electricity logs have parity with fuel logs.
"""

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.charging import ChargeSession
from app.schemas.electricity import ChargeSessionOut, ChargeStats


def ref_time(session: ChargeSession) -> datetime:
    return datetime.combine(session.charge_date, datetime.min.time())


def apply_efficiency_chain(rows: list) -> None:
    """Recompute distance / km-per-kWh / cost-per-km for full charges.

    Only consecutive full charges produce a distance interval, matching the
    fuel-log full-tank chaining rule. Mutates ``rows`` in place so it can be
    unit-tested without a DB.
    """
    ordered = sorted(rows, key=lambda r: (r.odometer_km, r.charge_date))
    prev = None
    for row in ordered:
        row.distance_km = None
        row.km_per_kwh = None
        row.cost_per_km = None
        if row.is_full_charge and prev is not None and prev.is_full_charge:
            distance = row.odometer_km - prev.odometer_km
            if distance > 0:
                row.distance_km = distance
                row.km_per_kwh = round(distance / row.kwh, 2) if row.kwh else None
                row.cost_per_km = round(row.total_cost / distance, 4)
        if row.is_full_charge:
            prev = row


async def recompute_efficiency(db: AsyncSession, vehicle_id: str) -> None:
    rows = list(
        (
            await db.scalars(
                select(ChargeSession).where(ChargeSession.vehicle_id == vehicle_id)
            )
        ).all()
    )
    apply_efficiency_chain(rows)


async def compute_charge_stats(db: AsyncSession, vehicle_id: str) -> ChargeStats:
    rows = list(
        (
            await db.scalars(
                select(ChargeSession)
                .where(ChargeSession.vehicle_id == vehicle_id)
                .order_by(ChargeSession.charge_date.asc())
            )
        ).all()
    )
    totals = await db.execute(
        select(
            func.coalesce(func.sum(ChargeSession.kwh), 0),
            func.coalesce(func.sum(ChargeSession.total_cost), 0),
        ).where(ChargeSession.vehicle_id == vehicle_id)
    )
    total_kwh, total_cost = totals.one()
    eff = [r for r in rows if r.km_per_kwh is not None]
    costs = [r for r in rows if r.cost_per_km is not None]
    series = [
        {
            "date": str(r.charge_date),
            "odometer": r.odometer_km,
            "km_per_kwh": r.km_per_kwh,
            "cost_per_km": r.cost_per_km,
            "price_per_kwh": r.price_per_kwh,
        }
        for r in rows
    ]
    last = rows[-1] if rows else None
    return ChargeStats(
        total_kwh=round(float(total_kwh), 2),
        total_cost=round(float(total_cost), 2),
        avg_km_per_kwh=round(sum(r.km_per_kwh for r in eff) / len(eff), 2) if eff else None,
        avg_cost_per_km=round(sum(r.cost_per_km for r in costs) / len(costs), 4) if costs else None,
        last_session=ChargeSessionOut.model_validate(last) if last else None,
        series=series,
    )
