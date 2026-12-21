"""Analytics routes: spend, TCO, cost per km, forecasts, insights."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.analytics import AnalyticsResponse
from app.services.ownership import get_accessible_vehicle
from app.services.tco import compute_analytics

router = APIRouter(prefix="/vehicles/{vehicle_id}/analytics", tags=["analytics"])


@router.get("", response_model=AnalyticsResponse)
async def analytics(
    vehicle_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> AnalyticsResponse:
    await get_accessible_vehicle(db, vehicle_id, user)
    return await compute_analytics(db, vehicle_id)
