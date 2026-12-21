<<<<<<< HEAD
"""Household invite routes: list/accept/deny pending invites."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_write
from app.db.session import get_db
from app.models.household import HouseholdInvite
from app.models.user import User
from app.schemas.household import HouseholdInviteOut
from app.services.household import accept_invite, deny_invite, list_invites
=======
"""Household invite routes (AUT-404). Pending household_members rows."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import settings
from app.db.session import get_db
from app.models.household import Household, HouseholdMember
from app.models.user import User
from app.schemas.household import HouseholdInviteOut
from app.services.household import accept_invite, deny_invite
>>>>>>> a4851389 (feat(aut-404): household service, schemas, routers, rate limit, registration)

router = APIRouter(prefix="/household-invites", tags=["household-invites"])


<<<<<<< HEAD
@router.get("", response_model=list[HouseholdInviteOut])
async def list_invites_route(
    db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> list[HouseholdInviteOut]:
    rows = await list_invites(db, user)
    return [HouseholdInviteOut(**r) for r in rows]


@router.post("/{invite_id}/accept", response_model=HouseholdInviteOut)
async def accept_invite_route(
    invite_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> HouseholdInviteOut:
    invite = await db.get(HouseholdInvite, invite_id)
    if invite is None:
        raise HTTPException(status_code=404, detail="Invite not found")
    result = await accept_invite(db, invite, user)
    return HouseholdInviteOut(**result)


@router.post("/{invite_id}/deny", status_code=204)
async def deny_invite_route(
    invite_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> None:
    invite = await db.get(HouseholdInvite, invite_id)
    if invite is None:
        raise HTTPException(status_code=404, detail="Invite not found")
=======
def _flag_or_404() -> None:
    if not settings.HOUSEHOLDS_ENABLED:
        raise HTTPException(status_code=404, detail="Not found")


async def _pending_invite_or_404(db: AsyncSession, invite_id: str, user: User) -> HouseholdMember:
    invite = await db.get(HouseholdMember, invite_id)
    if not invite or invite.status != "pending":
        raise HTTPException(status_code=404, detail="Invite not found")
    if invite.user_id != user.id:
        raise HTTPException(status_code=404, detail="Invite not found")
    return invite


async def _invite_out(db: AsyncSession, invite: HouseholdMember) -> HouseholdInviteOut:
    household = await db.get(Household, invite.household_id)
    inviter = await db.get(User, household.owner_user_id)
    return HouseholdInviteOut(id=invite.id, household_id=invite.household_id, household_name=household.name, inviter_name=inviter.display_name, role=invite.role, status=invite.status, created_at=invite.created_at)


@router.get("", response_model=list[HouseholdInviteOut])
async def list_household_invites(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)) -> list[HouseholdInviteOut]:
    _flag_or_404()
    rows = list((await db.scalars(select(HouseholdMember).where(HouseholdMember.user_id == user.id, HouseholdMember.status == "pending").order_by(HouseholdMember.created_at.desc()))).all())
    return [await _invite_out(db, r) for r in rows]


@router.post("/{invite_id}/accept", response_model=HouseholdInviteOut)
async def accept_household_invite(invite_id: str, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)) -> HouseholdInviteOut:
    _flag_or_404()
    invite = await _pending_invite_or_404(db, invite_id, user)
    await accept_invite(db, invite, user)
    return await _invite_out(db, invite)


@router.post("/{invite_id}/deny", status_code=204)
async def deny_household_invite(invite_id: str, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)) -> None:
    _flag_or_404()
    invite = await _pending_invite_or_404(db, invite_id, user)
>>>>>>> a4851389 (feat(aut-404): household service, schemas, routers, rate limit, registration)
    await deny_invite(db, invite, user)
