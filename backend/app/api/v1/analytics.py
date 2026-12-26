"""Analytics routes: spend, TCO, cost per km, forecasts, insights."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.models.vehicle import Vehicle
from app.schemas.analytics import AnalyticsResponse, HouseholdDashboardResponse
from app.services.ownership import get_accessible_vehicle
from app.services.tco import compute_analytics, compute_household_analytics

router = APIRouter(prefix="/vehicles/{vehicle_id}/analytics", tags=["analytics"])
household_router = APIRouter(prefix="/households", tags=["analytics"])


@router.get("", response_model=AnalyticsResponse)
async def analytics(
    vehicle_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> AnalyticsResponse:
    await get_accessible_vehicle(db, vehicle_id, user)
    return await compute_analytics(db, vehicle_id)


@household_router.get("/{user_id}/dashboard", response_model=HouseholdDashboardResponse)
async def household_dashboard(
    user_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> HouseholdDashboardResponse:
    """Aggregate TCO/fuel/service/mod totals across a user's household vehicles.

    Only the household owner (or an admin) may view their dashboard. Totals are
    the sum of per-vehicle analytics for the same vehicle set.
    """
    result = await db.execute(select(User).where(User.id == user_id))
    target = result.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="Household not found")
    if user.id != user_id and user.role != "admin":
        raise HTTPException(status_code=403, detail="Not your household")
    vehicle_ids = [
        str(v.id)
        for v in list(
            (
                await db.scalars(
                    select(Vehicle)
                    .where(Vehicle.user_id == user_id)
                    .order_by(Vehicle.nickname)
                )
            ).all()
        )
    ]
    return await compute_household_analytics(db, vehicle_ids)
