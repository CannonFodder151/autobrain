"""Household invite routes: list/accept/deny pending invites."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_write
from app.db.session import get_db
from app.models.household import HouseholdInvite
from app.models.user import User
from app.schemas.household import HouseholdInviteOut
from app.services.household import accept_invite, deny_invite, list_invites

router = APIRouter(prefix="/household-invites", tags=["household-invites"])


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
    await deny_invite(db, invite, user)
