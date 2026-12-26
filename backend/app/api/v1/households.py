"""Household routes: CRUD, vehicle links, members.

PRD AUT-404 §5: household groups an owner's vehicles under a single name for
shared read-only cost/maintenance dashboard viewing by invited members.
"""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_write
from app.db.session import get_db
from app.models.household import Household
from app.models.user import User
from app.schemas.household import (
    HouseholdCreate,
    HouseholdDashboard,
    HouseholdInviteCreate,
    HouseholdInviteOut,
    HouseholdMemberOut,
    HouseholdOut,
    HouseholdUpdate,
    HouseholdVehicleAdd,
)
from app.services.household import (
    add_vehicle_to_household,
    create_household,
    delete_household,
    get_household,
    household_dashboard,
    invite_member,
    list_members,
    list_user_households,
    remove_member,
    remove_vehicle_from_household,
    rename_household,
    _out as svc_out,
)

router = APIRouter(prefix="/households", tags=["households"])


def _household_or_404(household: Household | None, household_id: str) -> Household:
    if household is None:
        raise HTTPException(status_code=404, detail="Household not found")
    return household


@router.get("", response_model=list[HouseholdOut])
async def list_households(
    db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> list[HouseholdOut]:
    households = await list_user_households(db, user)
    return [HouseholdOut(**await svc_out(db, h)) for h in households]


@router.post("", response_model=HouseholdOut, status_code=201)
async def create_household_route(
    payload: HouseholdCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> HouseholdOut:
    household = await create_household(db, user, payload.name)
    return HouseholdOut(**await svc_out(db, household))


@router.patch("/{household_id}", response_model=HouseholdOut)
async def rename_household_route(
    household_id: str,
    payload: HouseholdUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> HouseholdOut:
    household = _household_or_404(await get_household(db, household_id), household_id)
    household = await rename_household(db, household, user, payload.name)
    return HouseholdOut(**await svc_out(db, household))


@router.delete("/{household_id}", status_code=204)
async def delete_household_route(
    household_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> None:
    household = _household_or_404(await get_household(db, household_id), household_id)
    await delete_household(db, household, user)


@router.post("/{household_id}/vehicles", response_model=HouseholdOut, status_code=201)
async def add_vehicle(
    household_id: str,
    payload: HouseholdVehicleAdd,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> HouseholdOut:
    household = _household_or_404(await get_household(db, household_id), household_id)
    household = await add_vehicle_to_household(db, household, user, payload.vehicle_id)
    return HouseholdOut(**await svc_out(db, household))


@router.delete("/{household_id}/vehicles/{vehicle_id}", status_code=204)
async def remove_vehicle(
    household_id: str,
    vehicle_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> None:
    household = _household_or_404(await get_household(db, household_id), household_id)
    await remove_vehicle_from_household(db, household, user, vehicle_id)


@router.post("/{household_id}/members", response_model=HouseholdInviteOut, status_code=202)
async def invite_member_route(
    household_id: str,
    payload: HouseholdInviteCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> HouseholdInviteOut:
    household = _household_or_404(await get_household(db, household_id), household_id)
    result = await invite_member(db, household, user, payload.email, payload.role)
    return HouseholdInviteOut(**result)


@router.get("/{household_id}/members", response_model=list[HouseholdMemberOut])
async def list_members_route(
    household_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> list[HouseholdMemberOut]:
    household = _household_or_404(await get_household(db, household_id), household_id)
    rows = await list_members(db, household, user)
    return [HouseholdMemberOut(**r) for r in rows]


@router.delete("/{household_id}/members/{member_id}", status_code=204)
async def remove_member_route(
    household_id: str,
    member_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> None:
    household = _household_or_404(await get_household(db, household_id), household_id)
    await remove_member(db, household, user, member_id)


@router.get("/{household_id}/dashboard", response_model=HouseholdDashboard)
async def dashboard(
    household_id: str,
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> HouseholdDashboard:
    household = _household_or_404(await get_household(db, household_id), household_id)
    data = await household_dashboard(db, household, from_date, to_date)
    return HouseholdDashboard(**data)
