"""Fleet dashboard API (AUT-2431)."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.logging import get_logger
from app.db.session import get_db
from app.models.fleet import FleetAlert, FleetTelemetrySample
from app.models.user import User
from app.models.vehicle import Vehicle
from app.schemas.fleet import FleetAlertOut, FleetVehicleOut

logger = get_logger(__name__)
router = APIRouter(prefix="/fleet", tags=["fleet"])


@router.get("/vehicles", response_model=list[FleetVehicleOut])
async def list_fleet_vehicles(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[FleetVehicleOut]:
    result = await db.execute(select(Vehicle).where(Vehicle.user_id == user.id))
    vehicles = result.scalars().all()
    out: list[FleetVehicleOut] = []
    for v in vehicles:
        latest = await db.execute(
            select(FleetTelemetrySample)
            .where(FleetTelemetrySample.vehicle_id == v.id)
            .order_by(FleetTelemetrySample.t0.desc())
            .limit(1)
        )
        sample = latest.scalar_one_or_none()
        out.append(
            FleetVehicleOut(
                id=v.id,
                nickname=v.nickname,
                status=sample.status if sample else "offline",
                speed_kph=sample.speed_kph if sample else None,
                lat=sample.lat if sample else None,
                lon=sample.lon if sample else None,
                heading_deg=sample.heading_deg if sample else None,
                odometer_km=sample.odometer_km if sample else v.odometer_km,
                last_seen_at=sample.t0 if sample else None,
            )
        )
    return out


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
    return FleetVehicleOut(
        id=vehicle.id,
        nickname=vehicle.nickname,
        status=sample.status if sample else "offline",
        speed_kph=sample.speed_kph if sample else None,
        lat=sample.lat if sample else None,
        lon=sample.lon if sample else None,
        heading_deg=sample.heading_deg if sample else None,
        odometer_km=sample.odometer_km if sample else vehicle.odometer_km,
        last_seen_at=sample.t0 if sample else None,
    )


@router.get("/alerts", response_model=list[FleetAlertOut])
async def list_fleet_alerts(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[FleetAlertOut]:
    vehicle_ids = [v.id for v in (await db.execute(
        select(Vehicle).where(Vehicle.user_id == user.id)
    )).scalars().all()]
    if not vehicle_ids:
        return []
    result = await db.execute(
        select(FleetAlert)
        .where(FleetAlert.vehicle_id.in_(vehicle_ids))
        .order_by(FleetAlert.ts.desc())
    )
    return [
        FleetAlertOut(
            id=a.id,
            vehicle_id=a.vehicle_id,
            type=a.type,
            severity=a.severity,
            ts=a.ts,
            acked_at=a.acked_at,
            acked_by=a.acked_by,
        )
        for a in result.scalars().all()
    ]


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


# In-memory fleet WS fan-out (ponytail: no auth/channel scoping; upgrade to
# per-company scoping when provider auth lands)
_fleet_ws: set[WebSocket] = set()


@router.post("/telemetry", status_code=204)
async def ingest_fleet_telemetry(
    body: dict,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> None:
    samples = body.get("samples") or []
    vehicle_ids = {s.get("vehicle_id") for s in samples if s.get("vehicle_id") is not None}
    if vehicle_ids:
        owned = await db.execute(
            select(Vehicle.id).where(
                Vehicle.id.in_(vehicle_ids), Vehicle.user_id == user.id
            )
        )
        if set(owned.scalars().all()) != vehicle_ids:
            raise HTTPException(status_code=403, detail="vehicle not owned")
    if len(samples) > 100:
        raise HTTPException(status_code=413, detail="batch too large")
    for s in samples:
        sid = None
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
            try:
                await ws.send_text(text)
            except Exception:
                stale.append(ws)
        for ws in stale:
            _fleet_ws.discard(ws)


# patch fleet_telemetry_ws to register clients
_orig = fleet_telemetry_ws


async def fleet_telemetry_ws(ws: WebSocket) -> None:
    await ws.accept()
    _fleet_ws.add(ws)
    await ws.send_text('{"event":"connected","payload":{}}')
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        _fleet_ws.discard(ws)
    except Exception:
        _fleet_ws.discard(ws)
