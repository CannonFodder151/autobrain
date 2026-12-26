"""Fleet dashboard API (AUT-2431)."""

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import authenticate_ws, get_current_user
from app.core.logging import get_logger
from app.db.session import get_db
from app.models.fleet import FleetAlert, FleetTelemetrySample
from app.models.user import User
from app.models.share import VehicleShare
from app.models.vehicle import Vehicle
from app.schemas.fleet import (
    FleetAlertOut,
    FleetAlertListOut,
    FleetVehicleOut,
    FleetVehicleListOut,
    coarse_coord,
)

logger = get_logger(__name__)
router = APIRouter(prefix="/fleet", tags=["fleet"])

MAX_LIST_LIMIT = 100


def _vehicle_out(v: Vehicle, sample: FleetTelemetrySample | None) -> FleetVehicleOut:
    privacy = v.location_privacy if v.location_privacy in ("exact", "coarse") else "exact"
    lat = sample.lat if sample else None
    lon = sample.lon if sample else None
    if privacy == "coarse":
        lat, lon = coarse_coord(lat), coarse_coord(lon)
    return FleetVehicleOut(
        id=v.id,
        nickname=v.nickname,
        status=sample.status if sample else "offline",
        speed_kph=sample.speed_kph if sample else None,
        lat=lat,
        lon=lon,
        heading_deg=sample.heading_deg if sample else None,
        odometer_km=sample.odometer_km if sample else v.odometer_km,
        last_seen_at=sample.t0 if sample else None,
        location_privacy=privacy,
    )


async def _latest_samples(db: AsyncSession, vehicle_ids: list[str]) -> dict[str, FleetTelemetrySample]:
    if not vehicle_ids:
        return {}
    latest = (
        select(FleetTelemetrySample.vehicle_id, func.max(FleetTelemetrySample.t0).label("t0"))
        .where(FleetTelemetrySample.vehicle_id.in_(vehicle_ids))
        .group_by(FleetTelemetrySample.vehicle_id)
        .subquery()
    )
    rows = (
        await db.execute(
            select(FleetTelemetrySample)
            .join(
                latest,
                (FleetTelemetrySample.vehicle_id == latest.c.vehicle_id)
                & (FleetTelemetrySample.t0 == latest.c.t0),
            )
            .where(FleetTelemetrySample.vehicle_id.in_(vehicle_ids))
        )
    ).scalars().all()
    return {r.vehicle_id: r for r in rows}


@router.get("/vehicles", response_model=FleetVehicleListOut)
async def list_fleet_vehicles(
    limit: int = Query(default=20, ge=1, le=MAX_LIST_LIMIT),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> FleetVehicleListOut:
    rows = (
        await db.execute(
            select(Vehicle)
            .where(Vehicle.user_id == user.id)
            .order_by(Vehicle.created_at, Vehicle.id)
            .limit(limit + 1)
            .offset(offset)
        )
    ).scalars().all()
    has_more = len(rows) > limit
    vehicles = rows[:limit]
    samples = await _latest_samples(db, [v.id for v in vehicles])
    return FleetVehicleListOut(
        items=[_vehicle_out(v, samples.get(v.id)) for v in vehicles],
        limit=limit,
        offset=offset,
        has_more=has_more,
    )


@router.get("/vehicles/{vehicle_id}", response_model=FleetVehicleOut)
async def get_fleet_vehicle(
    vehicle_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> FleetVehicleOut:
    vehicle = await db.get(Vehicle, vehicle_id)
    if not vehicle or vehicle.user_id != user.id:
        raise HTTPException(status_code=404, detail="Vehicle not found")
    samples = await _latest_samples(db, [vehicle.id])
    return _vehicle_out(vehicle, samples.get(vehicle.id))


@router.get("/alerts", response_model=FleetAlertListOut)
async def list_fleet_alerts(
    limit: int = Query(default=20, ge=1, le=MAX_LIST_LIMIT),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> FleetAlertListOut:
    vehicle_ids = [v.id for v in (await db.execute(
        select(Vehicle).where(Vehicle.user_id == user.id)
    )).scalars().all()]
    if not vehicle_ids:
        return FleetAlertListOut(items=[], limit=limit, offset=offset, has_more=False)
    rows = (
        await db.execute(
            select(FleetAlert)
            .where(FleetAlert.vehicle_id.in_(vehicle_ids))
            .order_by(FleetAlert.ts.desc(), FleetAlert.id.desc())
            .limit(limit + 1)
            .offset(offset)
        )
    ).scalars().all()
    has_more = len(rows) > limit
    rows = rows[:limit]
    return FleetAlertListOut(
        items=[
            FleetAlertOut(
                id=a.id,
                vehicle_id=a.vehicle_id,
                type=a.type,
                severity=a.severity,
                ts=a.ts,
                acked_at=a.acked_at,
                acked_by=a.acked_by,
            )
            for a in rows
        ],
        limit=limit,
        offset=offset,
        has_more=has_more,
    )


@router.post("/alerts/{alert_id}/ack", response_model=FleetAlertOut)
async def ack_fleet_alert(
    alert_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> FleetAlertOut:
    alert = await db.get(FleetAlert, alert_id)
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    vehicle = await db.get(Vehicle, alert.vehicle_id)
    if not vehicle or vehicle.user_id != user.id:
        raise HTTPException(status_code=404, detail="Alert not found")
    alert.acked_at = datetime.now(timezone.utc)
    alert.acked_by = user.id
    await db.commit()
    await db.refresh(alert)
    return FleetAlertOut(
        id=alert.id,
        vehicle_id=alert.vehicle_id,
        type=alert.type,
        severity=alert.severity,
        ts=alert.ts,
        acked_at=alert.acked_at,
        acked_by=alert.acked_by,
    )


async def fleet_telemetry_ws(ws: WebSocket, db: AsyncSession) -> None:
    user = await authenticate_ws(ws, db)
    if user is None:
        await ws.close(code=4401)
        return
    owned = (
        await db.scalars(select(Vehicle.id).where(Vehicle.user_id == user.id))
    ).all()
    shared = (
        await db.scalars(
            select(Vehicle.id)
            .join(VehicleShare, VehicleShare.vehicle_id == Vehicle.id)
            .where(
                VehicleShare.invitee_user_id == user.id,
                VehicleShare.status == "accepted",
            )
        )
    ).all()
    vehicle_ids = list(owned) + list(shared)
    await ws.accept()
    await ws.send_text(json.dumps({"event": "connected", "payload": {"vehicle_ids": vehicle_ids}}))
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        return
