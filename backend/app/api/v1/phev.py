"""PHEV dual-source tracking routes (AUT-459).

  * GET /vehicles/{id}/phev/metrics          — combined kWh/100km, L/100km, $/100km
  * GET /vehicles/{id}/phev/timeline         — unified charge + fuel + trip feed
  * GET /vehicles/{id}/phev/recommendations  — mode-switch cost optimisation (AI-enhanced, deterministic fallback)
  * GET /vehicles/{id}/phev/export.csv       — dual-source CSV breakdown
"""

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.phev import PhevMetricsOut, PhevRecommendationsOut, PhevTimelineOut
from app.services import phev as phev_svc
from app.services.ownership import get_accessible_vehicle

router = APIRouter(prefix="/vehicles/{vehicle_id}/phev", tags=["phev"])


@router.get("/metrics", response_model=PhevMetricsOut)
async def phev_metrics(
    vehicle_id: str,
    period_days: int | None = Query(default=365, ge=1, le=3650),
    electricity_price_per_kwh: float | None = Query(default=None, ge=0),
    fuel_price_per_litre: float | None = Query(default=None, ge=0),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> PhevMetricsOut:
    await get_accessible_vehicle(db, vehicle_id, user)
    return await phev_svc.compute_phev_metrics(
        db,
        vehicle_id,
        period_days=period_days,
        electricity_price_per_kwh=electricity_price_per_kwh,
        fuel_price_per_litre=fuel_price_per_litre,
    )


@router.get("/timeline", response_model=PhevTimelineOut)
async def phev_timeline(
    vehicle_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> PhevTimelineOut:
    await get_accessible_vehicle(db, vehicle_id, user)
    return await phev_svc.compute_phev_timeline(db, vehicle_id)


@router.get("/recommendations", response_model=PhevRecommendationsOut)
async def phev_recommendations(
    vehicle_id: str,
    electricity_price_per_kwh: float | None = Query(default=None, ge=0),
    fuel_price_per_litre: float | None = Query(default=None, ge=0),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> PhevRecommendationsOut:
    await get_accessible_vehicle(db, vehicle_id, user)
    return await phev_svc.compute_phev_recommendations(
        db,
        vehicle_id,
        electricity_price_per_kwh=electricity_price_per_kwh,
        fuel_price_per_litre=fuel_price_per_litre,
    )


@router.get("/export.csv")
async def phev_export_csv(
    vehicle_id: str,
    fy: int | None = Query(default=None, ge=2000, le=2100),
    electricity_price_per_kwh: float | None = Query(default=None, ge=0),
    fuel_price_per_litre: float | None = Query(default=None, ge=0),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    await get_accessible_vehicle(db, vehicle_id, user)
    filename, content = await phev_svc.build_export_csv(
        db,
        vehicle_id,
        fy=fy,
        electricity_price_per_kwh=electricity_price_per_kwh,
        fuel_price_per_litre=fuel_price_per_litre,
    )
    return Response(
        content=content,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
