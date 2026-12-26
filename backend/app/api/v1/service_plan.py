"""Explainable service-plan endpoint (AUT-400 Phase 0)."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import settings
from app.db.session import get_db
from app.models.user import User
from app.schemas.service_plan import ServicePlanResponse
from app.services.ownership import get_accessible_vehicle
from app.services.product_events import record_event
from app.services.service_plan import build_service_plan

router = APIRouter(prefix="/vehicles/{vehicle_id}", tags=["service-plan"])


@router.get("/service-plan", response_model=ServicePlanResponse)
async def get_service_plan(
    vehicle_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ServicePlanResponse:
    if not settings.SERVICE_PLAN_ENABLED:
        raise HTTPException(status_code=404, detail="Not found")
    vehicle = await get_accessible_vehicle(db, vehicle_id, user)
    plan = await build_service_plan(db, vehicle)
    await record_event(db, "service_plan_viewed", vehicle.id)
    await db.commit()
    return plan
