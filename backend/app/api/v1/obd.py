"""OBD-II routes.

Fault codes captured from a Bluetooth OBD2 adapter can be saved and enriched
here, live PID sessions can be streamed/ingested and exported, and freeze
frame/readiness/Mode 6 snapshots are stored for the vehicle. OBD access is
admin-granted per account; the VIN is updated only on explicit user action,
never silently on connect.
"""

import asyncio
import csv
import io
import time
from collections import deque
from datetime import datetime, timezone
from typing import Annotated
from xml.sax.saxutils import escape

from fastapi import APIRouter, Body, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect, Response
from pydantic import ValidationError
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import authenticate_ws, get_current_user, require_write
from app.core.config import settings
from app.db.session import get_db
from app.models.obd import ObdCode, ObdSample, ObdSession, ObdSnapshot
from app.models.user import User
from app.models.vehicle import Vehicle
from app.schemas.obd import (
    FreezeFrameIn,
    FreezeFrameOut,
    LiveSampleIn,
    LiveSampleOut,
    LiveSamplesIn,
    Mode6ItemIn,
    Mode6Out,
    ObdClearedCode,
    ObdClearOut,
    ObdCodeCreate,
    ObdCodeOut,
    ObdCodesReadRequest,
    ObdCodeUpdate,
    ObdPartRecommendation,
    ObdPartsRecommendationOut,
    ObdSessionOut,
    ObdSettingsOut,
    ObdVinRequest,
    ReadinessIn,
    ReadinessOut,
)
from app.schemas.vehicle import VehicleOut
from app.services.obd_dtc import describe_dtc, normalize_dtc
from app.services.obd_parts import recommend_parts_for_codes
from app.services.ownership import get_accessible_vehicle

router = APIRouter(prefix="/vehicles/{vehicle_id}/obd", tags=["obd"])


def _require_obd(user: User, vehicle: Vehicle) -> None:
    if not user.obd_enabled:
        raise HTTPException(
            status_code=403,
            detail="OBD access is not enabled for this account. Contact your administrator.",
        )


def _as_utc(dt: datetime | None) -> datetime:
    if dt is None:
        return datetime.now(timezone.utc)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _sample_from_in(session_id: str, payload: LiveSampleIn) -> ObdSample:
    return ObdSample(
        session_id=session_id,
        captured_at=_as_utc(payload.captured_at),
        **payload.model_dump(exclude={"captured_at"}),
    )


async def _get_session(db: AsyncSession, vehicle_id: str, session_id: str) -> ObdSession:
    session = await db.get(ObdSession, session_id)
    if not session or session.vehicle_id != vehicle_id:
        raise HTTPException(status_code=404, detail="OBD session not found")
    return session


async def _sample_count(db: AsyncSession, session_id: str) -> int:
    count = await db.scalar(
        select(func.count(ObdSample.id)).where(ObdSample.session_id == session_id)
    )
    return int(count or 0)


def _enforce_sample_quota(current: int, incoming: int) -> None:
    if current + incoming > settings.OBD_MAX_SAMPLES_PER_SESSION:
        raise HTTPException(
            status_code=413,
            detail="OBD session sample limit exceeded",
        )


@router.get("/settings", response_model=ObdSettingsOut)
async def obd_settings(
    vehicle_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ObdSettingsOut:
    await get_accessible_vehicle(db, vehicle_id, user)
    return ObdSettingsOut(enabled=user.obd_enabled, auto_connect=user.obd_auto_connect)


@router.post("/vin", response_model=VehicleOut)
async def set_obd_vin(
    vehicle_id: str,
    payload: ObdVinRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> Vehicle:
    vehicle = await get_accessible_vehicle(db, vehicle_id, user)
    _require_obd(user, vehicle)
    vehicle.vin = payload.vin
    await db.commit()
    await db.refresh(vehicle)
    return vehicle


# --- Fault codes ---


@router.get("/codes", response_model=list[ObdCodeOut])
async def list_codes(
    vehicle_id: str,
    q: str | None = Query(default=None, max_length=16),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[ObdCode]:
    await get_accessible_vehicle(db, vehicle_id, user)
    stmt = select(ObdCode).where(ObdCode.vehicle_id == vehicle_id)
    if q:
        stmt = stmt.where(ObdCode.code.ilike(f"%{q.upper()}%"))
    stmt = stmt.order_by(ObdCode.created_at.desc())
    return list((await db.scalars(stmt)).all())


@router.get("/codes/recommendations", response_model=ObdPartsRecommendationOut)
async def recommend_parts(
    vehicle_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ObdPartsRecommendationOut:
    """Map stored fault codes to recommended replacement parts with fitment confidence."""
    vehicle = await get_accessible_vehicle(db, vehicle_id, user)
    codes = list((await db.scalars(
        select(ObdCode).where(ObdCode.vehicle_id == vehicle_id)
    )).all())
    code_list = [c.code for c in codes]
    recs = recommend_parts_for_codes(code_list, vehicle)
    return ObdPartsRecommendationOut(
        vehicle_id=vehicle_id,
        codes=code_list,
        recommendations=[ObdPartRecommendation(**r) for r in recs],
    )

@router.post("/codes", response_model=ObdCodeOut, status_code=201)
async def add_code(
    vehicle_id: str,
    payload: ObdCodeCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> ObdCode:
    vehicle = await get_accessible_vehicle(db, vehicle_id, user)
    _require_obd(user, vehicle)
    code = normalize_dtc(payload.code)
    row = ObdCode(
        vehicle_id=vehicle_id,
        code=code,
        description=payload.description or describe_dtc(code),
        source=payload.source,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


@router.post("/codes/read", response_model=list[ObdCodeOut])
async def read_codes(
    vehicle_id: str,
    payload: ObdCodesReadRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> list[ObdCode]:
    """Persist codes read from the vehicle, enriching missing descriptions."""
    vehicle = await get_accessible_vehicle(db, vehicle_id, user)
    _require_obd(user, vehicle)
    codes: list[str] = []
    for raw in payload.codes:
        code = normalize_dtc(raw)
        if not code:
            raise HTTPException(status_code=422, detail="DTC code cannot be empty")
        if len(code) > 16:
            raise HTTPException(status_code=422, detail="DTC code is too long")
        if code not in codes:
            codes.append(code)

    existing = list(
        (await db.scalars(
            select(ObdCode).where(ObdCode.vehicle_id == vehicle_id, ObdCode.code.in_(codes))
        )).all()
    )
    by_code = {row.code: row for row in existing}
    result: list[ObdCode] = []
    for code in codes:
        row = by_code.get(code)
        if row is None:
            row = ObdCode(
                vehicle_id=vehicle_id,
                code=code,
                description=describe_dtc(code),
                source="obd",
            )
            db.add(row)
        elif not row.description:
            row.description = describe_dtc(code)
        result.append(row)
    await db.commit()
    for row in result:
        await db.refresh(row)
    return result


@router.post("/codes/clear", response_model=ObdClearOut)
async def clear_codes_with_details(
    vehicle_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> ObdClearOut:
    """Clear stored codes and return the cleared codes with descriptions."""
    vehicle = await get_accessible_vehicle(db, vehicle_id, user)
    _require_obd(user, vehicle)
    rows = list(
        (await db.scalars(
            select(ObdCode).where(ObdCode.vehicle_id == vehicle_id).order_by(ObdCode.created_at.desc())
        )).all()
    )
    cleared = [
        ObdClearedCode(code=row.code, description=row.description or describe_dtc(row.code))
        for row in rows
    ]
    await db.execute(delete(ObdCode).where(ObdCode.vehicle_id == vehicle_id))
    await db.commit()
    return ObdClearOut(cleared=len(cleared), codes=cleared)


@router.patch("/codes/{code_id}", response_model=ObdCodeOut)
async def update_code(
    vehicle_id: str,
    code_id: str,
    payload: ObdCodeUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> ObdCode:
    await get_accessible_vehicle(db, vehicle_id, user)
    code = await db.get(ObdCode, code_id)
    if not code or code.vehicle_id != vehicle_id:
        raise HTTPException(status_code=404, detail="OBD code not found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(code, key, value)
    await db.commit()
    await db.refresh(code)
    return code


@router.delete("/codes/{code_id}", status_code=204)
async def delete_code(
    vehicle_id: str,
    code_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> None:
    await get_accessible_vehicle(db, vehicle_id, user)
    code = await db.get(ObdCode, code_id)
    if not code or code.vehicle_id != vehicle_id:
        raise HTTPException(status_code=404, detail="OBD code not found")
    await db.delete(code)
    await db.commit()


@router.delete("/codes", status_code=204)
async def clear_codes(
    vehicle_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> None:
    vehicle = await get_accessible_vehicle(db, vehicle_id, user)
    _require_obd(user, vehicle)
    await db.execute(delete(ObdCode).where(ObdCode.vehicle_id == vehicle_id))
    await db.commit()


# --- Live sessions ---


@router.post("/sessions", response_model=ObdSessionOut, status_code=201)
async def start_session(
    vehicle_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> ObdSession:
    vehicle = await get_accessible_vehicle(db, vehicle_id, user)
    _require_obd(user, vehicle)
    vehicle_active = await db.scalar(
        select(func.count(ObdSession.id)).where(
            ObdSession.vehicle_id == vehicle_id, ObdSession.status == "active"
        )
    )
    if int(vehicle_active or 0) >= settings.OBD_MAX_ACTIVE_SESSIONS_PER_VEHICLE:
        raise HTTPException(status_code=429, detail="Vehicle active OBD session limit reached")
    user_active = await db.scalar(
        select(func.count(ObdSession.id))
        .join(Vehicle, Vehicle.id == ObdSession.vehicle_id)
        .where(Vehicle.user_id == user.id, ObdSession.status == "active")
    )
    if int(user_active or 0) >= settings.OBD_MAX_ACTIVE_SESSIONS_PER_USER:
        raise HTTPException(status_code=429, detail="User active OBD session limit reached")
    session = ObdSession(vehicle_id=vehicle_id, status="active", started_at=datetime.now(timezone.utc))
    db.add(session)
    await db.commit()
    await db.refresh(session)
    return session


@router.get("/sessions", response_model=list[ObdSessionOut])
async def list_sessions(
    vehicle_id: str,
    limit: int = Query(50, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[ObdSession]:
    vehicle = await get_accessible_vehicle(db, vehicle_id, user)
    _require_obd(user, vehicle)
    rows = await db.scalars(
        select(ObdSession)
        .where(ObdSession.vehicle_id == vehicle_id)
        .order_by(ObdSession.started_at.desc())
        .limit(limit)
    )
    return list(rows.all())


@router.get("/sessions/{session_id}", response_model=ObdSessionOut)
async def get_session(
    vehicle_id: str,
    session_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ObdSession:
    vehicle = await get_accessible_vehicle(db, vehicle_id, user)
    _require_obd(user, vehicle)
    return await _get_session(db, vehicle_id, session_id)


@router.post("/sessions/{session_id}/stop", response_model=ObdSessionOut)
async def stop_session(
    vehicle_id: str,
    session_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> ObdSession:
    vehicle = await get_accessible_vehicle(db, vehicle_id, user)
    _require_obd(user, vehicle)
    session = await _get_session(db, vehicle_id, session_id)
    if session.status != "stopped":
        session.status = "stopped"
        session.ended_at = datetime.now(timezone.utc)
        await db.commit()
        await db.refresh(session)
    return session


@router.post("/sessions/{session_id}/samples", response_model=list[LiveSampleOut], status_code=201)
async def ingest_samples(
    vehicle_id: str,
    session_id: str,
    payload: LiveSamplesIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> list[ObdSample]:
    vehicle = await get_accessible_vehicle(db, vehicle_id, user)
    _require_obd(user, vehicle)
    session = await _get_session(db, vehicle_id, session_id)
    if session.status != "active":
        raise HTTPException(status_code=409, detail="OBD session is not active")
    _enforce_sample_quota(await _sample_count(db, session.id), len(payload.samples))
    rows = [_sample_from_in(session.id, sample) for sample in payload.samples]
    db.add_all(rows)
    await db.commit()
    return rows


@router.get("/sessions/{session_id}/samples", response_model=list[LiveSampleOut])
async def list_samples(
    vehicle_id: str,
    session_id: str,
    limit: int = Query(500, ge=1, le=5000),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[ObdSample]:
    vehicle = await get_accessible_vehicle(db, vehicle_id, user)
    _require_obd(user, vehicle)
    await _get_session(db, vehicle_id, session_id)
    rows = await db.scalars(
        select(ObdSample)
        .where(ObdSample.session_id == session_id)
        .order_by(ObdSample.captured_at.asc())
        .limit(limit)
    )
    return list(rows.all())


@router.get("/sessions/{session_id}/export")
async def export_session(
    vehicle_id: str,
    session_id: str,
    fmt: str = Query("csv", pattern="^(csv|kml)$"),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    vehicle = await get_accessible_vehicle(db, vehicle_id, user)
    _require_obd(user, vehicle)
    session = await _get_session(db, vehicle_id, session_id)
    max_rows = settings.OBD_EXPORT_MAX_ROWS
    samples = list(
        (await db.scalars(
            select(ObdSample)
            .where(ObdSample.session_id == session_id)
            .order_by(ObdSample.captured_at.asc())
            .limit(max_rows + 1)
        )).all()
    )
    if len(samples) > max_rows:
        raise HTTPException(
            status_code=413,
            detail="OBD export exceeds maximum row limit",
        )
    if fmt == "kml":
        content = _samples_kml(session, samples).encode("utf-8")
        return Response(
            content=content,
            media_type="application/vnd.google-earth.kml+xml",
            headers={"Content-Disposition": f'attachment; filename="obd-session-{session.id}.kml"'},
        )
    content = _samples_csv(samples)
    return Response(
        content=content,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="obd-session-{session.id}.csv"'},
    )


def _samples_csv(samples: list[ObdSample]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Captured At", "RPM", "Speed (km/h)", "Coolant (°C)", "Engine Load (%)",
        "MAF (g/s)", "Throttle (%)", "Intake Air Temp (°C)", "Latitude", "Longitude",
    ])
    for s in samples:
        writer.writerow([
            s.captured_at.isoformat() if s.captured_at else "",
            s.rpm, s.speed, s.coolant, s.load, s.maf, s.throttle, s.iat, s.lat, s.lng,
        ])
    return b"\xef\xbb\xbf" + buf.getvalue().encode("utf-8")


def _samples_kml(session: ObdSession, samples: list[ObdSample]) -> str:
    placemarks: list[str] = []
    for s in samples:
        if s.lat is None or s.lng is None:
            continue
        values = [
            ("RPM", s.rpm), ("Speed", s.speed), ("Coolant", s.coolant), ("Load", s.load),
            ("MAF", s.maf), ("Throttle", s.throttle), ("IAT", s.iat),
        ]
        desc = ", ".join(f"{label}: {value}" for label, value in values if value is not None)
        when = s.captured_at.isoformat() if s.captured_at else ""
        placemarks.append(
            "<Placemark>"
            f"<name>{escape(when)}</name>"
            f"<description>{escape(desc)}</description>"
            f"<Point><coordinates>{s.lng},{s.lat},0</coordinates></Point>"
            "</Placemark>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
        f"<name>OBD session {escape(session.id)}</name>"
        + "".join(placemarks)
        + "</Document></kml>"
    )


@router.websocket("/sessions/{session_id}/live")
async def live_session_ws(
    ws: WebSocket,
    vehicle_id: str,
    session_id: str,
    db: AsyncSession = Depends(get_db),
) -> None:
    user = await authenticate_ws(ws, db)
    if user is None:
        await ws.close(code=4401)
        return
    try:
        await get_accessible_vehicle(db, vehicle_id, user)
    except HTTPException:
        await ws.close(code=4404)
        return
    if user.role == "demo" or not user.obd_enabled:
        await ws.close(code=4403)
        return
    session = await db.get(ObdSession, session_id)
    if not session or session.vehicle_id != vehicle_id:
        await ws.close(code=4404)
        return
    if session.status != "active":
        await ws.close(code=4409)
        return
    await ws.accept()
    await ws.send_json({"event": "connected", "payload": {"session_id": session.id}})
    frame_times: deque[float] = deque()
    try:
        while True:
            try:
                raw = await asyncio.wait_for(
                    ws.receive_text(),
                    timeout=settings.OBD_WS_IDLE_TIMEOUT_SECONDS or None,
                )
            except asyncio.TimeoutError:
                await ws.close(code=4408)
                return
            now = time.monotonic()
            while frame_times and now - frame_times[0] >= 1.0:
                frame_times.popleft()
            if len(frame_times) >= settings.OBD_WS_MAX_FRAMES_PER_SEC:
                await ws.close(code=4429)
                return
            frame_times.append(now)
            if len(raw.encode("utf-8")) > settings.OBD_WS_MAX_FRAME_BYTES:
                await ws.close(code=1009)
                return
            await db.refresh(session)
            if session.status != "active":
                await ws.close(code=4409)
                return
            try:
                payload = LiveSampleIn.model_validate_json(raw)
            except ValidationError:
                await ws.send_json({"event": "error", "detail": "invalid sample payload"})
                continue
            if await _sample_count(db, session.id) >= settings.OBD_MAX_SAMPLES_PER_SESSION:
                await ws.close(code=4429)
                return
            sample = _sample_from_in(session.id, payload)
            db.add(sample)
            await db.commit()
            await ws.send_json({
                "event": "sample",
                "payload": LiveSampleOut.model_validate(sample).model_dump(mode="json"),
            })
    except WebSocketDisconnect:
        return


# --- Freeze frame, readiness monitors, Mode 6 ---


@router.post("/freeze-frames", response_model=FreezeFrameOut, status_code=201)
async def add_freeze_frame(
    vehicle_id: str,
    payload: FreezeFrameIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> FreezeFrameOut:
    vehicle = await get_accessible_vehicle(db, vehicle_id, user)
    _require_obd(user, vehicle)
    data = payload.model_dump(mode="json", exclude={"captured_at"})
    data["dtc"] = normalize_dtc(payload.dtc)
    row = ObdSnapshot(
        vehicle_id=vehicle_id,
        kind="freeze_frame",
        data=data,
        captured_at=_as_utc(payload.captured_at),
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _freeze_out(row)


@router.get("/freeze-frames", response_model=list[FreezeFrameOut])
async def list_freeze_frames(
    vehicle_id: str,
    limit: int = Query(100, ge=1, le=1000),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[FreezeFrameOut]:
    vehicle = await get_accessible_vehicle(db, vehicle_id, user)
    _require_obd(user, vehicle)
    rows = await db.scalars(
        select(ObdSnapshot)
        .where(ObdSnapshot.vehicle_id == vehicle_id, ObdSnapshot.kind == "freeze_frame")
        .order_by(ObdSnapshot.captured_at.desc())
        .limit(limit)
    )
    return [_freeze_out(row) for row in rows.all()]


@router.post("/readiness", response_model=ReadinessOut, status_code=201)
async def add_readiness(
    vehicle_id: str,
    payload: ReadinessIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> ReadinessOut:
    vehicle = await get_accessible_vehicle(db, vehicle_id, user)
    _require_obd(user, vehicle)
    row = ObdSnapshot(
        vehicle_id=vehicle_id,
        kind="readiness",
        data=payload.model_dump(mode="json", exclude={"captured_at"}),
        captured_at=_as_utc(payload.captured_at),
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _readiness_out(row)


@router.get("/readiness", response_model=list[ReadinessOut])
async def list_readiness(
    vehicle_id: str,
    limit: int = Query(100, ge=1, le=1000),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[ReadinessOut]:
    vehicle = await get_accessible_vehicle(db, vehicle_id, user)
    _require_obd(user, vehicle)
    rows = await db.scalars(
        select(ObdSnapshot)
        .where(ObdSnapshot.vehicle_id == vehicle_id, ObdSnapshot.kind == "readiness")
        .order_by(ObdSnapshot.captured_at.desc())
        .limit(limit)
    )
    return [_readiness_out(row) for row in rows.all()]


@router.post("/mode6", response_model=list[Mode6Out], status_code=201)
async def add_mode6(
    vehicle_id: str,
    payload: Annotated[list[Mode6ItemIn], Body(min_length=1, max_length=1000)],
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> list[Mode6Out]:
    vehicle = await get_accessible_vehicle(db, vehicle_id, user)
    _require_obd(user, vehicle)
    captured_at = datetime.now(timezone.utc)
    rows: list[ObdSnapshot] = []
    for item in payload:
        data = item.model_dump(mode="json")
        data["mid"] = str(item.mid)
        data["tid"] = str(item.tid)
        data["raw"] = None if item.raw is None else str(item.raw)
        row = ObdSnapshot(
            vehicle_id=vehicle_id, kind="mode6", data=data, captured_at=captured_at
        )
        db.add(row)
        rows.append(row)
    await db.commit()
    for row in rows:
        await db.refresh(row)
    return [_mode6_out(row) for row in rows]


@router.get("/mode6", response_model=list[Mode6Out])
async def list_mode6(
    vehicle_id: str,
    limit: int = Query(100, ge=1, le=1000),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[Mode6Out]:
    vehicle = await get_accessible_vehicle(db, vehicle_id, user)
    _require_obd(user, vehicle)
    rows = await db.scalars(
        select(ObdSnapshot)
        .where(ObdSnapshot.vehicle_id == vehicle_id, ObdSnapshot.kind == "mode6")
        .order_by(ObdSnapshot.captured_at.desc())
        .limit(limit)
    )
    return [_mode6_out(row) for row in rows.all()]


def _freeze_out(row: ObdSnapshot) -> FreezeFrameOut:
    d = row.data or {}
    return FreezeFrameOut(
        id=row.id,
        vehicle_id=row.vehicle_id,
        dtc=d.get("dtc", ""),
        captured_at=row.captured_at,
        rpm=d.get("rpm"),
        speed=d.get("speed"),
        coolant=d.get("coolant"),
        load=d.get("load"),
        maf=d.get("maf"),
        throttle=d.get("throttle"),
        iat=d.get("iat"),
    )


def _readiness_out(row: ObdSnapshot) -> ReadinessOut:
    d = row.data or {}
    return ReadinessOut(
        id=row.id,
        vehicle_id=row.vehicle_id,
        mil=bool(d.get("mil", False)),
        dtc_count=int(d.get("dtc_count", 0)),
        ready=bool(d.get("ready", False)),
        monitors=d.get("monitors") or {},
        captured_at=row.captured_at,
    )


def _mode6_out(row: ObdSnapshot) -> Mode6Out:
    d = row.data or {}
    return Mode6Out(
        id=row.id,
        vehicle_id=row.vehicle_id,
        mid=str(d.get("mid", "")),
        tid=str(d.get("tid", "")),
        value=d.get("value"),
        raw=None if d.get("raw") is None else str(d.get("raw")),
        captured_at=row.captured_at,
    )
