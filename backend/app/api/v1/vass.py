"""VASS routes: POST /vass/check and GET /vass/rules (AUT-2482).

Deterministic compliance checks against ``vass_rules``. No LLM call anywhere in
the path; the engine is a table lookup plus a status fold.
"""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.vass import VASRule
from app.models.user import User
from app.schemas.vass import VASCheckRequest, VASCheckResponse, VASRuleOut
from app.services.vass import vass_check

router = APIRouter(prefix="/vass", tags=["vass"])


@router.post("/check", response_model=VASCheckResponse)
async def vass_check_endpoint(
    payload: VASCheckRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> VASCheckResponse:
    """Deterministic compliance check for a modification against a vehicle class."""
    result = vass_check(
        mod_category=payload.mod_category,
        mod_name=payload.mod_name,
        vehicle_class=payload.vehicle_class,
        mod_description=payload.mod_description,
        db=db,
    )
    return VASCheckResponse(
        status=result.status,
        matched_rules=result.matched_rules,
        applied_standards=result.applied_standards,
        conditions=result.conditions,
        notes=result.notes,
        checked_at=result.checked_at,
    )


@router.get("/rules", response_model=list[VASRuleOut])
async def list_vass_rules(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    mod_category: str | None = None,
    vehicle_class: str | None = None,
    is_active: bool = True,
) -> list[VASRuleOut]:
    """List rules (newest-standard-first), filtered by stored enum values."""
    stmt = select(VASRule)
    if mod_category is not None:
        stmt = stmt.where(VASRule.mod_category == mod_category)
    if vehicle_class is not None:
        stmt = stmt.where(VASRule.vehicle_class == vehicle_class)
    if is_active:
        stmt = stmt.where(VASRule.is_active.is_(True))
    stmt = stmt.order_by(VASRule.standard_ref.asc())
    rows = list((await db.execute(stmt)).scalars().all())
    return [_rule_out(r) for r in rows]


def _rule_out(row: VASRule) -> VASRuleOut:
    return VASRuleOut(
        id=row.id,
        mod_category=row.mod_category,
        mod_name=row.mod_name,
        mod_description=row.mod_description,
        vehicle_class=row.vehicle_class,
        standard_type=row.standard_type,
        standard_ref=row.standard_ref,
        standard_section=row.standard_section,
        standard_title=row.standard_title,
        default_status=row.default_status.value if hasattr(row.default_status, "value") else row.default_status,
        conditions=row.conditions,
        notes=row.notes,
        is_active=row.is_active,
    )
