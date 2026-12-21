"""Analytics routes: spend, TCO, cost per km, forecasts, insights.

The per-vehicle computation is delegated to the shared analytics service
(``app.services.analytics``) so the household dashboard and the per-vehicle
endpoint share a single source of truth (AUT-404 A9). Optional ``from``/``to``
(inclusive YYYY-MM-DD) bounds the window; omitted params preserve the legacy
all-time result unchanged.
"""

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.services.analytics import compute_vehicle_analytics
from app.services.ownership import get_accessible_vehicle
from app.db.session import get_db
from app.models.user import User
from app.schemas.analytics import AnalyticsResponse

router = APIRouter(prefix="/vehicles/{vehicle_id}/analytics", tags=["analytics"])


@router.get("", response_model=AnalyticsResponse)
async def analytics(
    vehicle_id: str,
    date_from: str | None = Query(default=None, description="Inclusive start date (YYYY-MM-DD)"),
    date_to: str | None = Query(default=None, description="Inclusive end date (YYYY-MM-DD)"),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> AnalyticsResponse:
    await get_accessible_vehicle(db, vehicle_id, user)
    data = await compute_vehicle_analytics(db, vehicle_id, date_from=date_from, date_to=date_to)
    return AnalyticsResponse(**data)
