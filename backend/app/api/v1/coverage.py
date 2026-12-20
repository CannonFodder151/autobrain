"""Coverage matrix endpoint (AUT-401 Phase 0)."""

from typing import Any

from fastapi import APIRouter

from app.core.config import settings
from app.services.coverage_registry import get_coverage_matrix

router = APIRouter(prefix="/coverage", tags=["coverage"])


@router.get("/matrix")
async def coverage_matrix() -> dict[str, Any]:
    matrix = get_coverage_matrix()
    matrix["enhancedCoverageEnabled"] = bool(settings.ENHANCED_COVERAGE_ENABLED)
    return matrix
