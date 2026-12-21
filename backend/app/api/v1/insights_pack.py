"""Ownership Insights Pack routes (AUT-405 Phase 0)."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.logging import get_logger
from app.db.session import get_db
from app.models.user import User
from app.services.export import export_insights_pack_pdf
from app.services.insights_pack import build_insights_pack
from app.services.ownership import get_accessible_vehicle

logger = get_logger(__name__)
router = APIRouter(prefix="/vehicles/{vehicle_id}/insights-pack", tags=["insights-pack"])


def _require_enabled() -> None:
    if not settings.INSIGHTS_PACK_ENABLED:
        raise HTTPException(status_code=404, detail="Not found")


@router.get("")
async def get_insights_pack(
    vehicle_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    _require_enabled()
    vehicle = await get_accessible_vehicle(db, vehicle_id, user)
    pack = await build_insights_pack(db, vehicle, user)
    if user.role != "demo":
        logger.info("insights_pack_viewed", vehicle_id=vehicle.id)
    return pack


@router.get("/export")
async def export_insights_pack(
    vehicle_id: str,
    format: str = Query(default="pdf"),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    _require_enabled()
    vehicle = await get_accessible_vehicle(db, vehicle_id, user)
    if format != "pdf":
        raise HTTPException(status_code=400, detail="Only format=pdf is supported")
    pack = await build_insights_pack(db, vehicle, user)
    content = export_insights_pack_pdf(pack)
    if user.role != "demo":
        logger.info("insights_pack_exported", vehicle_id=vehicle.id, format="pdf")
    filename = f"ownership-report-{vehicle.id}-{date.today().isoformat()}.pdf"
    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
