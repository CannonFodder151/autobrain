"""EV/PHEV electricity charge efficiency helpers."""

from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.electricity import ElectricityLog
from app.models.receipt import Receipt

async def link_receipt(db: AsyncSession, vehicle_id: str, receipt_id: str | None) -> str | None:
    if not receipt_id:
        return None
    r = await db.get(Receipt, receipt_id)
    if not r or r.vehicle_id != vehicle_id:
        raise HTTPException(status_code=404, detail="Receipt not found for this vehicle")
    return receipt_id

async def recompute_efficiency(db: AsyncSession, vehicle_id: str) -> None:
    rows = list((await db.scalars(
        select(ElectricityLog)
        .where(ElectricityLog.vehicle_id == vehicle_id)
        .order_by(ElectricityLog.odometer_km, ElectricityLog.charge_date)
    )).all())
    prev = None
    for log in rows:
        log.km_per_kwh = None
        log.cost_per_km = None
        if log.is_full_charge and prev is not None and prev.is_full_charge:
            distance = log.odometer_km - prev.odometer_km
            if distance > 0 and log.kwh > 0:
                log.km_per_kwh = round(distance / log.kwh, 2)
                log.cost_per_km = round(log.total_cost / distance, 4)
        if log.is_full_charge:
            prev = log
