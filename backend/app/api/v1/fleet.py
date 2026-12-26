"""Fleet dashboard API (AUT-2431)."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.logging import get_logger
from app.db.session import get_db
from app.models.fleet import FleetAlert, FleetTelemetrySample
from app.models.user import User
from app.models.vehicle import Vehicle
from app.schemas.fleet import FleetAlertOut, FleetAlertsPage, FleetVehicleOut, FleetVehiclesPage

logger = get_logger(__name__)
router = APIRouter(prefix="/fleet", tags=["fleet"])


@router.get("/vehicles", response_model=FleetVehiclesPage)
async def list_fleet_vehicles(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    limit: int = Query(default=50, ge=1, le=200, description="Page size."),
    offset: int = Query(default=0, ge=0, description="Number of items to skip."),
) -> FleetVehiclesPage:
    vehicles_stmt = select(Vehicle).where(Vehicle.user_id == user.id)
    total = await db.scalar(select(func.count()).select_from(vehicles_stmt.subquery()))
    result = await db.execute(vehicles_stmt.offset(offset).limit(limit))
    vehicles = result.scalars().all()
    coarse = user.gps_privacy_mode == "coarse"
    out: list[FleetVehicleOut] = []
    for v in vehicles:
        latest = await db.execute(
            select(FleetTelemetrySample)
            .where(FleetTelemetrySample.vehicle_id == v.id)
            .order_by(FleetTelemetrySample.t0.desc())
            .limit(1)
        )
        sample = latest.scalar_one_or_none()
        lat = sample.lat if sample else None
        lon = sample.lon if sample else None
        if coarse:
            lat = round(lat, 1) if lat is not None else None
            lon = round(lon, 1) if lon is not None else None
        out.append(
            FleetVehicleOut(
                id=v.id,
                nickname=v.nickname,
                status=sample.status if sample else "offline",
                speed_kph=sample.speed_kph if sample else None,
                lat=lat,
                lon=lon,
                heading_deg=sample.heading_deg if sample else None,
                odometer_km=sample.odometer_km if sample else v.odometer_km,
                last_seen_at=sample.t0 if sample else None,
            )
        )
    return FleetVehiclesPage(
        items=out,
        limit=limit,
        offset=offset,
        total=total or 0,
        has_more=offset + len(out) < (total or 0),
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
    latest = await db.execute(
        select(FleetTelemetrySample)
        .where(FleetTelemetrySample.vehicle_id == vehicle.id)
        .order_by(FleetTelemetrySample.t0.desc())
        .limit(1)
    )
    sample = latest.scalar_one_or_none()
    lat = sample.lat if sample else None
    lon = sample.lon if sample else None
    if user.gps_privacy_mode == "coarse":
        lat = round(lat, 1) if lat is not None else None
        lon = round(lon, 1) if lon is not None else None
    return FleetVehicleOut(
        id=vehicle.id,
        nickname=vehicle.nickname,
        status=sample.status if sample else "offline",
        speed_kph=sample.speed_kph if sample else None,
        lat=lat,
        lon=lon,
        heading_deg=sample.heading_deg if sample else None,
        odometer_km=sample.odometer_km if sample else vehicle.odometer_km,
        last_seen_at=sample.t0 if sample else None,
    )


@router.get("/alerts", response_model=FleetAlertsPage)
async def list_fleet_alerts(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    limit: int = Query(default=50, ge=1, le=200, description="Page size."),
    offset: int = Query(default=0, ge=0, description="Number of items to skip."),
) -> FleetAlertsPage:
    vehicle_ids = [v.id for v in (await db.execute(
        select(Vehicle).where(Vehicle.user_id == user.id)
    )).scalars().all()]
    if not vehicle_ids:
        return FleetAlertsPage(items=[], limit=limit, offset=offset, total=0, has_more=False)
    base = select(FleetAlert).where(FleetAlert.vehicle_id.in_(vehicle_ids))
    total = await db.scalar(select(func.count()).select_from(base.subquery()))
    result = await db.execute(
        base.order_by(FleetAlert.ts.desc()).offset(offset).limit(limit)
    )
    rows = result.scalars().all()
    return FleetAlertsPage(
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
        total=total or 0,
        has_more=offset + len(rows) < (total or 0),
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


async def fleet_telemetry_ws(ws: WebSocket) -> None:
    await ws.accept()
    await ws.send_text('{"event":"connected","payload":{}}')
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        return


# In-memory fleet WS fan-out (company/user scoped)
_fleet_ws: set[WebSocket] = set()
_fleet_ws_users: dict[WebSocket, str] = {}


@router.post("/telemetry", status_code=204)
async def ingest_fleet_telemetry(
    body: dict,
    db: AsyncSession = Depends(get_db),
) -> None:
    samples = body.get("samples") or []
    if len(samples) > 100:
        raise HTTPException(status_code=413, detail="batch too large")
    for s in samples:
        t0 = datetime.fromisoformat(str(s["t0"]).replace("Z", "+00:00"))
        existing = await db.execute(
            select(FleetTelemetrySample).where(
                FleetTelemetrySample.vehicle_id == s["vehicle_id"],
                FleetTelemetrySample.t0 == t0,
            )
        )
        if existing.scalar_one_or_none() is not None:
            continue
        row = FleetTelemetrySample(
            vehicle_id=s["vehicle_id"],
            t0=t0,
            lat=float(s.get("lat", 0.0)),
            lon=float(s.get("lon", 0.0)),
            speed_kph=float(s.get("speed_kph", 0.0)),
            heading_deg=float(s.get("heading_deg", 0.0)),
            status=str(s.get("status", "idle")),
            odometer_km=float(s.get("odometer_km", 0.0)),
        )
        db.add(row)
        await db.flush()
        await db.commit()
        vehicle = await db.get(Vehicle, s["vehicle_id"])
        owner_id = vehicle.user_id if vehicle else None
        msg = {
            "event": "telemetry",
            "payload": {
                "vehicle_id": s["vehicle_id"],
                "t0": s["t0"],
                "lat": s.get("lat"),
                "lon": s.get("lon"),
                "speed_kph": s.get("speed_kph"),
                "heading_deg": s.get("heading_deg"),
                "status": s.get("status"),
                "odometer_km": s.get("odometer_km"),
            },
        }
        import json as _json
        text = _json.dumps(msg)
        stale = []
        for ws in list(_fleet_ws):
            if owner_id is not None and _fleet_ws_users.get(ws) != owner_id:
                continue
            try:
                await ws.send_text(text)
            except Exception:
                stale.append(ws)
        for ws in stale:
            _fleet_ws.discard(ws)
            _fleet_ws_users.pop(ws, None)


async def fleet_telemetry_ws(ws: WebSocket, db: AsyncSession) -> None:
    from app.api.deps import authenticate_ws

    user = await authenticate_ws(ws, db)
    if user is None:
        await ws.close(code=4401)
        return
    await ws.accept()
    _fleet_ws.add(ws)
    _fleet_ws_users[ws] = user.id
    await ws.send_text('{"event":"connected","payload":{}}')
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        _fleet_ws.discard(ws)
        _fleet_ws_users.pop(ws, None)
