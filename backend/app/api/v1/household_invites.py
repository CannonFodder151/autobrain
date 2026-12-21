"""Household invite routes (AUT-404).

Top-level ``/household-invites*`` per PRD §7: list pending invites addressed to
the current user, accept (A2 dual-grant: delete legacy shares on the
household's vehicles), and deny. Invites are generic 202 on creation
(handled in ``households.py`` POST ``/households/{id}/members``) and are
rate-limited there; here accept/deny are idempotent membership transitions.

Gate: ``HOUSEHOLDS_ENABLED`` default off -> 404 (A8).
"""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import settings
from app.db.session import get_db
from app.models.household import Household, HouseholdMember, HouseholdVehicle
from app.models.share import VehicleShare
from app.models.user import User
from app.schemas.household import HouseholdMemberOut

router = APIRouter(prefix="/household-invites", tags=["household-invites"])


def _require_enabled() -> None:
    if not settings.HOUSEHOLDS_ENABLED:
        raise HTTPException(status_code=404, detail="Households are not enabled")


@router.get("", response_model=list[HouseholdMemberOut])
async def list_my_invites(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[HouseholdMemberOut]:
    """Pending invites addressed to the current user."""
    _require_enabled()
    rows = list((await db.scalars(
        select(HouseholdMember)
        .where(HouseholdMember.user_id == user.id, HouseholdMember.status == "pending")
        .order_by(HouseholdMember.created_at.desc())
    )).all())
    out: list[HouseholdMemberOut] = []
    for m in rows:
        member_user = await db.get(User, m.user_id)
        out.append(HouseholdMemberOut(
            user_id=m.user_id,
            display_name=member_user.display_name if member_user else "Unknown",
            role=m.role,
            status=m.status,
            accepted_at=m.accepted_at,
        ))
    return out


@router.post("/{member_id}/accept", response_model=HouseholdMemberOut)
async def accept_invite(
    member_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> HouseholdMemberOut:
    """Accept a pending household invite (A2 dual-grant: delete legacy shares)."""
    _require_enabled()
    member = await db.get(HouseholdMember, member_id)
    if not member or member.user_id != user.id or member.status != "pending":
        raise HTTPException(status_code=404, detail="Invite not found")
    household = await db.get(Household, member.household_id)
    if not household:
        raise HTTPException(status_code=404, detail="Household not found")
    member.status = "accepted"
    member.accepted_at = datetime.now(timezone.utc)
    # Dual-grant (A2c): delete legacy accepted shares on this household's
    # vehicles so the household viewer role governs.
    vehicle_ids = list((await db.scalars(
        select(HouseholdVehicle.vehicle_id).where(HouseholdVehicle.household_id == household.id)
    )).all())
    if vehicle_ids:
        await db.execute(
            VehicleShare.__table__.delete().where(
                VehicleShare.vehicle_id.in_(vehicle_ids),
                VehicleShare.invitee_user_id == user.id,
                VehicleShare.status == "accepted",
            )
        )
    await db.commit()
    await db.refresh(member)
    return HouseholdMemberOut(
        user_id=member.user_id,
        display_name=user.display_name,
        role=member.role,
        status=member.status,
        accepted_at=member.accepted_at,
    )


@router.post("/{member_id}/deny", status_code=204)
async def deny_invite(
    member_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> None:
    _require_enabled()
    member = await db.get(HouseholdMember, member_id)
    if not member or member.user_id != user.id or member.status != "pending":
        raise HTTPException(status_code=404, detail="Invite not found")
    await db.execute(HouseholdMember.__table__.delete().where(HouseholdMember.id == member_id))
    await db.commit()
