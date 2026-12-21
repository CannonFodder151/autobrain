"""Household management routes (AUT-404). All routes return 404 when the flag is off (A8)."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import settings
from app.db.session import get_db
from app.models.household import Household
from app.models.user import User
from app.schemas.household import HouseholdCreate, HouseholdInviteCreate, HouseholdMemberOut, HouseholdOut, HouseholdVehicleLink
from app.services.household import (accept_invite, add_vehicle, create_household, delete_household, deny_invite, invite_member, list_households, list_members, remove_member, remove_vehicle, rename_household)
from app.services.rate_limit import require_household_invite_rate_limit

router = APIRouter(prefix="/households", tags=["households"])


def _flag_or_404() -> None:
    if not settings.HOUSEHOLDS_ENABLED:
        raise HTTPException(status_code=404, detail="Not found")


async def _household_or_404(db: AsyncSession, household_id: str) -> Household:
    household = await db.get(Household, household_id)
    if not household:
        raise HTTPException(status_code=404, detail="Household not found")
    return household


@router.get("", response_model=list[HouseholdOut])
async def list_households_route(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)) -> list[Household]:
    _flag_or_404()
    return await list_households(db, user)


@router.post("", response_model=HouseholdOut, status_code=201)
async def create_household_route(payload: HouseholdCreate, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)) -> Household:
    _flag_or_404()
    return await create_household(db, user, payload.name)


@router.patch("/{household_id}", response_model=HouseholdOut)
async def rename_household_route(household_id: str, payload: HouseholdCreate, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)) -> Household:
    _flag_or_404()
    household = await _household_or_404(db, household_id)
    return await rename_household(db, household, user, payload.name)


@router.delete("/{household_id}", status_code=204)
async def delete_household_route(household_id: str, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)) -> None:
    _flag_or_404()
    household = await _household_or_404(db, household_id)
    await delete_household(db, household, user)


@router.post("/{household_id}/vehicles", status_code=204)
async def add_household_vehicle(household_id: str, payload: HouseholdVehicleLink, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)) -> None:
    _flag_or_404()
    household = await _household_or_404(db, household_id)
    await add_vehicle(db, household, payload.vehicle_id, user)


@router.delete("/{household_id}/vehicles/{vehicle_id}", status_code=204)
async def remove_household_vehicle(household_id: str, vehicle_id: str, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)) -> None:
    _flag_or_404()
    household = await _household_or_404(db, household_id)
    await remove_vehicle(db, household, vehicle_id, user)


@router.post("/{household_id}/members", status_code=202)
async def invite_household_member(household_id: str, payload: HouseholdInviteCreate, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user), _rl: User = Depends(require_household_invite_rate_limit)) -> dict:
    _flag_or_404()
    household = await _household_or_404(db, household_id)
    await invite_member(db, household, payload.email, user)
    return {"message": "If an account exists, an invite has been created."}


@router.get("/{household_id}/members", response_model=list[HouseholdMemberOut])
async def list_household_members(household_id: str, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)) -> list[dict]:
    _flag_or_404()
    household = await _household_or_404(db, household_id)
    return await list_members(db, household, user)


@router.delete("/{household_id}/members/{member_id}", status_code=204)
async def remove_household_member(household_id: str, member_id: str, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)) -> None:
    _flag_or_404()
    household = await _household_or_404(db, household_id)
    await remove_member(db, household, member_id, user)
