"""Electricity / charge-session routes (AUT-459).

CRUD + stats parity with the fuel router. Endpoint shape matches the existing
Flutter electricity screens: /vehicles/{id}/electricity.
"""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_write
from app.db.session import get_db
from app.models.charging import ChargeSession
from app.models.user import User
from app.schemas.electricity import (
    ChargeSessionCreate,
    ChargeSessionOut,
    ChargeSessionUpdate,
    ChargeStats,
)
from app.services import electricity as elec_svc
from app.services import fuel as fuel_svc
from app.services.events import add_event
from app.services.odometer import sync_odometer
from app.services.ownership import get_accessible_vehicle

router = APIRouter(prefix="/vehicles/{vehicle_id}/electricity", tags=["electricity"])


@router.get("", response_model=list[ChargeSessionOut])
async def list_charge_sessions(
    vehicle_id: str,
    fy: int | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[ChargeSession]:
    await get_accessible_vehicle(db, vehicle_id, user)
    q = select(ChargeSession).where(ChargeSession.vehicle_id == vehicle_id)
    if fy:
        q = q.where(
            ChargeSession.charge_date >= date(fy - 1, 7, 1),
            ChargeSession.charge_date <= date(fy, 6, 30),
        )
    rows = await db.scalars(q.order_by(ChargeSession.charge_date.desc()))
    return list(rows)


@router.post("", response_model=ChargeSessionOut, status_code=201)
async def add_charge_session(
    vehicle_id: str,
    payload: ChargeSessionCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> ChargeSession:
    vehicle = await get_accessible_vehicle(db, vehicle_id, user)
    total = (
        payload.total_cost
        if payload.total_cost
        else round(payload.kwh * payload.price_per_kwh, 2)
    )
    receipt_id = await fuel_svc.link_receipt(db, vehicle_id, payload.receipt_id)
    session = ChargeSession(
        vehicle_id=vehicle_id,
        total_cost=total,
        receipt_id=receipt_id,
        **payload.model_dump(exclude={"total_cost", "receipt_id"}),
    )
    db.add(session)
    await db.flush()
    await elec_svc.recompute_efficiency(db, vehicle_id)
    await sync_odometer(db, vehicle, payload.odometer_km, elec_svc.ref_time(session))
    await add_event(
        db,
        vehicle_id,
        "charge",
        f"Charge {payload.kwh:.1f} kWh @ {payload.odometer_km:,} km",
        payload.charge_date,
        payload.odometer_km,
        total,
        session.id,
    )
    await db.commit()
    await db.refresh(session)
    return session


@router.patch("/{session_id}", response_model=ChargeSessionOut)
async def update_charge_session(
    vehicle_id: str,
    session_id: str,
    payload: ChargeSessionUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> ChargeSession:
    await get_accessible_vehicle(db, vehicle_id, user)
    session = await db.get(ChargeSession, session_id)
    if not session or session.vehicle_id != vehicle_id:
        raise HTTPException(status_code=404, detail="Charge session not found")
    data = payload.model_dump(exclude_unset=True)
    if "receipt_id" in data:
        data["receipt_id"] = await fuel_svc.link_receipt(db, vehicle_id, data["receipt_id"])
    if "total_cost" in data and data["total_cost"] is None:
        data.pop("total_cost")
    if data.get("total_cost") is None:
        data["total_cost"] = round(
            data.get("kwh", session.kwh)
            * data.get("price_per_kwh", session.price_per_kwh),
            2,
        )
    for key, value in data.items():
        setattr(session, key, value)
    if session.odometer_km <= 0:
        raise HTTPException(status_code=422, detail="odometer_km must be positive")
    await elec_svc.recompute_efficiency(db, vehicle_id)
    await db.flush()
    vehicle = await get_accessible_vehicle(db, vehicle_id, user)
    await sync_odometer(db, vehicle, session.odometer_km, elec_svc.ref_time(session))
    await db.commit()
    await db.refresh(session)
    return session


@router.delete("/{session_id}", status_code=204)
async def delete_charge_session(
    vehicle_id: str,
    session_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> None:
    await get_accessible_vehicle(db, vehicle_id, user)
    session = await db.get(ChargeSession, session_id)
    if not session or session.vehicle_id != vehicle_id:
        raise HTTPException(status_code=404, detail="Charge session not found")
    await db.delete(session)
    await elec_svc.recompute_efficiency(db, vehicle_id)
    await db.commit()


@router.get("/stats", response_model=ChargeStats)
async def charge_stats(
    vehicle_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await get_accessible_vehicle(db, vehicle_id, user)
    return await elec_svc.compute_charge_stats(db, vehicle_id)
