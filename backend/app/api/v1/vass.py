"""VASS API routes."""

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_write
from app.db.session import get_db
from app.models.user import User
from app.models.vass import VASRule
from app.schemas.vass import VASCheckRequest, VASCheckResponse, VASRuleCreate, VASRuleOut, VASRuleUpdate
from app.services import vass as vass_service

router = APIRouter(prefix="/vass", tags=["vass"])


@router.post("/check", response_model=VASCheckResponse)
async def vass_check(
    payload: VASCheckRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> VASCheckResponse:
    result = await vass_service.check(
        db, payload.mod_category, payload.mod_name, payload.vehicle_class, payload.mod_description
    )
    matched = [
        VASRuleOut(
            id=m.id, standard_ref=m.standard_ref, standard_section=m.standard_section,
            standard_title=m.standard_title, default_status=m.default_status,
            conditions=m.conditions, notes=m.notes,
        )
        for m in result.matched_rules
    ]
    return VASCheckResponse(
        status=result.status, matched_rules=matched, applied_standards=result.applied_standards,
        conditions=result.conditions, notes=result.notes,
        checked_at=datetime.now(timezone.utc),
    )


@router.get("/rules", response_model=list[VASRuleOut])
async def list_rules(
    mod_category: Optional[str] = None,
    vehicle_class: Optional[str] = None,
    is_active: bool = Query(default=True),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[VASRuleOut]:
    stmt = select(VASRule).where(VASRule.is_active == is_active).order_by(VASRule.standard_ref)
    if mod_category is not None:
        stmt = stmt.where(VASRule.mod_category == mod_category)
    if vehicle_class is not None:
        stmt = stmt.where(VASRule.vehicle_class == vehicle_class)
    rows = await db.scalars(stmt)
    out = []
    for r in rows:
        out.append(VASRuleOut(
            id=r.id, standard_ref=r.standard_ref, standard_section=r.standard_section,
            standard_title=r.standard_title, default_status=r.default_status,
            conditions=r.conditions, notes=r.notes,
        ))
    return out


@router.post("/rules", response_model=VASRuleOut, status_code=201)
async def create_rule(
    payload: VASRuleCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> VASRuleOut:
    existing = await db.scalar(
        select(VASRule).where(
            VASRule.mod_category == payload.mod_category,
            VASRule.mod_name == payload.mod_name,
            VASRule.vehicle_class == payload.vehicle_class,
        )
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="duplicate rule")
    rule = VASRule(**payload.model_dump())
    db.add(rule)
    await db.commit()
    await db.refresh(rule)
    return VASRuleOut(
        id=rule.id, standard_ref=rule.standard_ref, standard_section=rule.standard_section,
        standard_title=rule.standard_title, default_status=rule.default_status,
        conditions=rule.conditions, notes=rule.notes,
    )


@router.patch("/rules/{rule_id}", response_model=VASRuleOut)
async def update_rule(
    rule_id: str,
    payload: VASRuleUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> VASRuleOut:
    rule = await db.get(VASRule, rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="rule not found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(rule, key, value)
    await db.commit()
    await db.refresh(rule)
    return VASRuleOut(
        id=rule.id, standard_ref=rule.standard_ref, standard_section=rule.standard_section,
        standard_title=rule.standard_title, default_status=rule.default_status,
        conditions=rule.conditions, notes=rule.notes,
    )


@router.delete("/rules/{rule_id}", status_code=204)
async def delete_rule(
    rule_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> None:
    rule = await db.get(VASRule, rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="rule not found")
    await db.delete(rule)
    await db.commit()
