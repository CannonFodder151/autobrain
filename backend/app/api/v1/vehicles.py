"""Vehicle routes: CRUD, rego lookup, timeline."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_write
from app.services.rate_limit import require_rego_rate_limit
from app.services.ownership import (
    clear_primary,
    effective_feature_owner,
    get_accessible_vehicle,
    get_owned_vehicle,
    resolve_active_vehicle,
    set_selected_vehicle,
    sync_odometer_from_fuel,
)
from app.core.config import settings
from app.core.logging import get_logger
from app.db.session import get_db
from app.models.share import VehicleShare
from app.models.user import User
from app.models.vehicle import Vehicle
from app.schemas.vehicle import (
    RegoLookupRequest,
    RegoLookupResponse,
    ShareCreate,
    ShareOut,
    TimelineEventOut,
    VehicleCreate,
    VehicleOut,
    VehicleSelect,
    VehicleUpdate,
)
from app.schemas.valuation import ValuationRequest, ValuationResponse
from app.models.user import User
from app.db.session import get_db
from app.api.deps import get_current_user
from app.services.ownership import get_accessible_vehicle, require_vehicle_write
from app.services.rate_limit import require_ai_rate_limit
from app.services.ai_client import estimate_value
from app.services.market_data import get_market_data
from app.models.diagnostic import Diagnostic
from app.models.fuel import FuelLog
from app.models.mod import Modification
from app.models.service import ServiceRecord
from app.models.valuation import ValuationSnapshot
from sqlalchemy import select
import json
from datetime import date, timedelta
from app.services.rego import lookup_rego
from app.services.vehicle import (
    enforce_vehicle_limit,
    get_vehicle_timeline,
    invite_share,
    list_user_vehicles,
    list_vehicle_shares,
)

logger = get_logger(__name__)
router = APIRouter(prefix="/vehicles", tags=["vehicles"])

# Resale valuation endpoints (alias)
@router.get("/{vehicle_id}/resale", response_model=ValuationResponse)
async def resale_valuation(
    vehicle_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    _: User = Depends(require_ai_rate_limit),
) -> ValuationResponse:
    """Get resale valuation for a vehicle (alias for valuation endpoint)."""
    vehicle = await get_accessible_vehicle(db, vehicle_id, user)

    # Demo accounts get a realistic sample valuation instead of an AI call.
    # Check demo first so a demo account flagged free_account still gets sample data.
    if user.free_account and user.role != "demo":
        raise HTTPException(
            status_code=403,
            detail="Valuation is an AI feature and is disabled on the free plan. Upgrade to enable it.",
        )

    if user.role == "demo":
        today = date.today()
        return ValuationResponse(
            estimated_value=24500.0,
            low=21800.0,
            high=27900.0,
            currency="AUD",
            factors={
                "base_value": 28000.0,
                "odometer_adjustment": -3200.0,
                "condition_adjustment": 900.0,
                "mods_adjustment": 1300.0,
                "service_history_adjustment": -1500.0,
                "notes": "Sample valuation shown on the demo account. "
                         "The AI valuation engine runs on real accounts.",
            },
            recommendations=[
                "Recent full service history adds confidence to the estimate.",
                "Addressing the worn brake pads would lift the value slightly.",
                "Maintain the service log — buyers pay more for documented cars.",
            ],
            trend=[
                {"date": str(today - timedelta(days=2 * 365)), "value": 21000.0},
                {"date": str(today - timedelta(days=365)), "value": 22500.0},
                {"date": str(today), "value": 24500.0},
            ],
            model="demo-sample",
        )

    # For non-demo users, delegate to the full valuation logic
    services = list((await db.scalars(
        select(ServiceRecord).where(
            ServiceRecord.vehicle_id == vehicle_id,
            ServiceRecord.status == "completed",
        )
    )).all())
    mods = list((await db.scalars(
        select(Modification).where(Modification.vehicle_id == vehicle_id)
    )).all())
    fuel = list((await db.scalars(
        select(FuelLog).where(FuelLog.vehicle_id == vehicle_id).order_by(FuelLog.fill_date)
    )).all())
    diagnostics = list((await db.scalars(
        select(Diagnostic).where(Diagnostic.vehicle_id == vehicle_id)
    )).all())
    market = await get_market_data(db, vehicle.make, vehicle.model, vehicle.year, vehicle.vehicle_type)
    last_service_days = None
    if services:
        last_service = max(s.service_date for s in services)
        last_service_days = (date.today() - last_service).days
    data = {
        "vehicle": {
            "make": vehicle.make, "model": vehicle.model, "year": vehicle.year,
            "engine": vehicle.engine, "odometer_km": vehicle.odometer_km,
            "condition": vehicle.condition,
            "vehicle_type": vehicle.vehicle_type,
        },
        "service_count": len(services),
        "total_service_cost": sum(s.cost for s in services),
        "last_service_days_ago": last_service_days,
        "diagnostics": [
            {"severity": d.severity, "status": d.status, "estimated_cost": d.estimated_cost}
            for d in diagnostics
        ],
        "mods": [{"name": m.name, "category": m.category, "cost": m.cost} for m in mods],
        "fuel_avg_l_per_100km": (
            round(sum(f.l_per_100km for f in fuel if f.l_per_100km) / sum(1 for f in fuel if f.l_per_100km), 2)
            if any(f.l_per_100km for f in fuel) else None
        ),
        "market": market,
    }
    result = await estimate_value(data)
    if not result:
        raise HTTPException(status_code=503, detail="Valuation engine unavailable")
    result["market"] = market
    snapshot = ValuationSnapshot(
        vehicle_id=vehicle_id,
        estimated_value=result["estimated_value"],
        low=result["low"],
        high=result["high"],
        currency=result.get("currency", "AUD"),
        factors=json.dumps(result.get("factors", {})),
        recommendations=json.dumps(result.get("recommendations", [])),
    )
    db.add(snapshot)
    await db.commit()
    history = list((await db.scalars(
        select(ValuationSnapshot).where(ValuationSnapshot.vehicle_id == vehicle_id)
    )).all())
    result["trend"] = [
        {"date": str(s.created_at.date()), "value": s.estimated_value}
        for s in history
    ]
    return ValuationResponse(**result)


@router.get("/{vehicle_id}/resale-valuations", response_model=list)
async def resale_valuations_history(
    vehicle_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list:
    """Get historical resale valuations for a vehicle (alias for valuation history)."""
    await get_accessible_vehicle(db, vehicle_id, user)
    rows = await db.scalars(
        select(ValuationSnapshot)
        .where(ValuationSnapshot.vehicle_id == vehicle_id)
        .order_by(ValuationSnapshot.created_at.desc())
    )
    return list(rows)


@router.get("", response_model=list[VehicleOut])
async def list_vehicles(
    db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> list[Vehicle]:
    return await list_user_vehicles(db, user)


@router.post("", response_model=VehicleOut, status_code=201)
async def create_vehicle(
    payload: VehicleCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> Vehicle:
    await enforce_vehicle_limit(db, user)
    if payload.is_primary:
        await clear_primary(db, user)
    vehicle = Vehicle(user_id=user.id, **payload.model_dump())
    db.add(vehicle)
    await db.commit()
    await db.refresh(vehicle)
    return vehicle


@router.get("/selected", response_model=VehicleOut)
async def get_selected(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Vehicle:
    """Resolve and return the user's active vehicle (selected → primary → first)."""
    vehicle = await resolve_active_vehicle(db, user)
    if vehicle is None:
        raise HTTPException(status_code=404, detail="No vehicle available")
    return await sync_odometer_from_fuel(db, vehicle)


@router.patch("/selected", response_model=VehicleOut)
async def patch_selected(
    payload: VehicleSelect,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> Vehicle:
    """Set or clear the user's selected vehicle (vehicle-selection context)."""
    vehicle = await set_selected_vehicle(db, user, payload.vehicle_id)
    if vehicle is None:
        # Cleared selection — resolve fallback so app always has a context.
        vehicle = await resolve_active_vehicle(db, user)
    if vehicle is None:
        raise HTTPException(status_code=404, detail="No vehicle available")
    return await sync_odometer_from_fuel(db, vehicle)


@router.get("/{vehicle_id}", response_model=VehicleOut)
async def get_vehicle(
    vehicle_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Vehicle:
    vehicle = await get_accessible_vehicle(db, vehicle_id, user)
    return await sync_odometer_from_fuel(db, vehicle)


@router.patch("/{vehicle_id}", response_model=VehicleOut)
async def update_vehicle(
    vehicle_id: str,
    payload: VehicleUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> Vehicle:
    vehicle = await get_owned_vehicle(db, vehicle_id, user)
    if payload.is_primary:
        await clear_primary(db, user)
    data = payload.model_dump(exclude_unset=True)
    odo_set = data.pop("odometer_km", None)
    for key, value in data.items():
        setattr(vehicle, key, value)
    if odo_set is not None:
        from app.services.odometer import sync_odometer
        await sync_odometer(db, vehicle, odo_set)
    await db.commit()
    await db.refresh(vehicle)
    return vehicle


@router.delete("/{vehicle_id}", status_code=204)
async def delete_vehicle(
    vehicle_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> None:
    vehicle = await get_owned_vehicle(db, vehicle_id, user)
    from app.services.backup import unlink_vehicle_from_households
    await unlink_vehicle_from_households(db, vehicle_id)
    await db.execute(
        delete(VehicleShare).where(VehicleShare.vehicle_id == vehicle_id)
    )
    await db.delete(vehicle)
    await db.commit()


@router.post("/rego-lookup", response_model=RegoLookupResponse)
async def rego_lookup(
    payload: RegoLookupRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_rego_rate_limit),
) -> RegoLookupResponse:
    """Populate vehicle details from an Australian registration plate + state.

    Free plans can't use rego lookup, except on a vehicle shared with them
    where the owner's plan applies.

    When called with a ``vehicle_id`` and the lookup returns status/expiry,
    the values are persisted on the vehicle (AUT-2416). Status/expiry are
    derived in two places: per-request from this endpoint, and daily by the
    rego-refresh sweep (AUT-2414).
    """
    if payload.vehicle_id:
        vehicle = await require_vehicle_write(db, payload.vehicle_id, user)
        owner = await effective_feature_owner(db, vehicle, user)
        if user.role == "demo" or owner.free_account:
            raise HTTPException(
                status_code=403,
                detail="Rego lookup is disabled on the free plan. Upgrade to enable it.",
            )
    elif user.role == "demo" or user.free_account:
        raise HTTPException(
            status_code=403,
            detail="Rego lookup is disabled on the free plan. Upgrade to enable it.",
        )
    result = await lookup_rego(payload.rego, payload.jurisdiction, payload.state, payload.vehicle_type)
    if not result:
        raise HTTPException(status_code=404, detail="No registration data found for this plate")
    if payload.vehicle_id:
        await _persist_rego_on_vehicle(db, vehicle, result)
    return RegoLookupResponse(**result)


async def _persist_rego_on_vehicle(db, vehicle: Vehicle, result: dict) -> None:
    """Cache rego status + expiry on the vehicle after a successful lookup.

    The expiry is parsed as a ``date`` so the daily Celery sweep can do
    arithmetic on it. The ``rego_checked_at`` timestamp is set to ``now()`` so
    ops can see how stale the cache is (the daily sweep re-fetches anyway).
    """
    from datetime import datetime, timezone

    vehicle.rego_status = result.get("status") or "registered"
    expiry_raw = result.get("expiry_date")
    if expiry_raw:
        try:
            vehicle.rego_expiry_date = date.fromisoformat(expiry_raw)
        except (ValueError, TypeError):
            vehicle.rego_expiry_date = None
    else:
        vehicle.rego_expiry_date = None
    vehicle.rego_checked_at = datetime.now(timezone.utc)
    await db.commit()


@router.get("/{vehicle_id}/timeline", response_model=list[TimelineEventOut])
async def get_timeline(
    vehicle_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list:
    await get_accessible_vehicle(db, vehicle_id, user)
    return await get_vehicle_timeline(db, vehicle_id)


@router.post("/{vehicle_id}/shares", response_model=ShareOut, status_code=201)
async def create_share(
    vehicle_id: str,
    payload: ShareCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> dict:
    """Share a vehicle with another AutoBrain account by email."""
    if settings.HOUSEHOLDS_ENABLED:
        raise HTTPException(
            status_code=410,
            detail="Legacy vehicle sharing is disabled when households are enabled. Invite via /households/{id}/members instead.",
        )
    await get_owned_vehicle(db, vehicle_id, user)
    return await invite_share(db, vehicle_id, user, payload.email)


@router.get("/{vehicle_id}/shares", response_model=list[ShareOut])
async def list_shares(
    vehicle_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[dict]:
    await get_owned_vehicle(db, vehicle_id, user)
    return await list_vehicle_shares(db, vehicle_id)
