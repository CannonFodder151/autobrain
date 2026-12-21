"""Household multi-vehicle management routes (AUT-404).

Gate: ``HOUSEHOLDS_ENABLED`` default off -> all routes 404 (A8).

Invites are generic 202 that never disclose account existence (A4) and are
rate-limited. Single-owner invariant (A1): only the household owner may manage
vehicles/members; the owner is ``households.owner_user_id`` and is never stored
as a member row. Household viewers get read-only vehicle access via
``require_vehicle_write`` (denied 403) and read allowlist via
``get_accessible_vehicle``.
"""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import settings
from app.db.session import get_db
from app.models.household import Household, HouseholdMember, HouseholdVehicle
from app.models.notification import NotificationPreference
from app.models.user import User
from app.models.vehicle import Vehicle
from app.schemas.household import DashboardOut, HouseholdCreate, HouseholdMemberOut, HouseholdOut, HouseholdVehicleOut
from app.services.analytics import compute_household_analytics
from app.services.billing import plan_for_user
from app.services.household_export import build_household_export
from app.services.rate_limit import require_household_invite_rate_limit

router = APIRouter(prefix="/households", tags=["households"])


def _require_enabled() -> None:
    """All household/invite routes 404 when the feature flag is off (A8)."""
    if not settings.HOUSEHOLDS_ENABLED:
        raise HTTPException(status_code=404, detail="Households are not enabled")


async def _require_owner(db: AsyncSession, household: Household, user: User) -> None:
    if household.owner_user_id != user.id:
        raise HTTPException(status_code=404, detail="Household not found")


async def _require_paid_garage(user: User) -> None:
    """A3 tier gate: create/add member/add vehicle needs active paid garage plan."""
    if user.free_account or plan_for_user(user) != "garage":
        raise HTTPException(
            status_code=403,
            detail="Households require an active paid Garage plan. Upgrade to manage households.",
        )


async def _purge_member_prefs(db: AsyncSession, user_id: str, household_id: str) -> None:
    """Delete a member's NotificationPreference rows for the household's vehicles (AC5)."""
    vehicle_ids = list((await db.scalars(
        select(HouseholdVehicle.vehicle_id).where(HouseholdVehicle.household_id == household_id)
    )).all())
    if vehicle_ids:
        await db.execute(
            NotificationPreference.__table__.delete().where(
                NotificationPreference.user_id == user_id,
                NotificationPreference.vehicle_id.in_(vehicle_ids),
            )
        )


async def _household_out(db: AsyncSession, household: Household, user: User) -> HouseholdOut:
    links = list((await db.scalars(
        select(HouseholdVehicle).where(HouseholdVehicle.household_id == household.id)
    )).all())
    vehicles: list[HouseholdVehicleOut] = []
    for link in links:
        vehicle = await db.get(Vehicle, link.vehicle_id)
        if vehicle:
            vehicles.append(HouseholdVehicleOut(vehicle_id=vehicle.id, nickname=vehicle.nickname, shared=True))

    members = list((await db.scalars(
        select(HouseholdMember)
        .where(HouseholdMember.household_id == household.id)
        .order_by(HouseholdMember.status, HouseholdMember.created_at)
    )).all())
    member_outs: list[HouseholdMemberOut] = []
    for m in members:
        member_user = await db.get(User, m.user_id)
        if not member_user:
            continue
        # Viewers never see emails (A5); only display name/role/status.
        member_outs.append(HouseholdMemberOut(
            user_id=m.user_id,
            display_name=member_user.display_name,
            role=m.role,
            status=m.status,
            accepted_at=m.accepted_at,
        ))

    return HouseholdOut(
        id=household.id,
        name=household.name,
        owner_user_id=household.owner_user_id,
        vehicles=vehicles,
        members=member_outs,
        created_at=household.created_at,
    )


@router.get("", response_model=list[HouseholdOut])
async def list_households(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[HouseholdOut]:
    _require_enabled()
    rows = list((await db.scalars(
        select(Household).where(
            (Household.owner_user_id == user.id)
            | Household.id.in_(
                select(HouseholdMember.household_id).where(
                    HouseholdMember.user_id == user.id,
                    HouseholdMember.status == "accepted",
                )
            )
        ).order_by(Household.created_at.desc())
    )).all())
    return [await _household_out(db, h, user) for h in rows]


@router.post("", response_model=HouseholdOut, status_code=status.HTTP_201_CREATED)
async def create_household(
    payload: HouseholdCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> HouseholdOut:
    _require_enabled()
    await _require_paid_garage(user)
    household = Household(name=payload.name.strip(), owner_user_id=user.id)
    db.add(household)
    await db.commit()
    await db.refresh(household)
    return await _household_out(db, household, user)


@router.patch("/{household_id}", response_model=HouseholdOut)
async def rename_household(
    household_id: str,
    payload: HouseholdCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> HouseholdOut:
    _require_enabled()
    household = await db.get(Household, household_id)
    if not household:
        raise HTTPException(status_code=404, detail="Household not found")
    await _require_owner(db, household, user)
    household.name = payload.name.strip()
    await db.commit()
    await db.refresh(household)
    return await _household_out(db, household, user)


@router.delete("/{household_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_household(
    household_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> None:
    _require_enabled()
    household = await db.get(Household, household_id)
    if not household:
        raise HTTPException(status_code=404, detail="Household not found")
    await _require_owner(db, household, user)
    for m in (await db.scalars(
        select(HouseholdMember).where(HouseholdMember.household_id == household_id)
    )).all():
        await _purge_member_prefs(db, m.user_id, household_id)
    await db.execute(HouseholdMember.__table__.delete().where(HouseholdMember.household_id == household_id))
    await db.execute(HouseholdVehicle.__table__.delete().where(HouseholdVehicle.household_id == household_id))
    await db.execute(Household.__table__.delete().where(Household.id == household_id))
    await db.commit()


@router.post("/{household_id}/vehicles", response_model=HouseholdOut, status_code=status.HTTP_201_CREATED)
async def add_household_vehicle(
    household_id: str,
    payload: dict,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> HouseholdOut:
    _require_enabled()
    await _require_paid_garage(user)
    household = await db.get(Household, household_id)
    if not household:
        raise HTTPException(status_code=404, detail="Household not found")
    await _require_owner(db, household, user)
    vehicle_id = payload.get("vehicle_id")
    vehicle = await db.get(Vehicle, vehicle_id)
    if not vehicle or vehicle.user_id != household.owner_user_id:
        raise HTTPException(status_code=404, detail="Vehicle not found")
    existing = await db.scalar(
        select(HouseholdVehicle).where(HouseholdVehicle.vehicle_id == vehicle_id)
    )
    if existing:
        raise HTTPException(status_code=409, detail="Vehicle already linked to a household")
    db.add(HouseholdVehicle(household_id=household_id, vehicle_id=vehicle_id, added_by_user_id=user.id))
    await db.commit()
    return await _household_out(db, household, user)


@router.delete("/{household_id}/vehicles/{vehicle_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_household_vehicle(
    household_id: str,
    vehicle_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> None:
    _require_enabled()
    household = await db.get(Household, household_id)
    if not household:
        raise HTTPException(status_code=404, detail="Household not found")
    await _require_owner(db, household, user)
    link = await db.scalar(
        select(HouseholdVehicle).where(
            HouseholdVehicle.household_id == household_id,
            HouseholdVehicle.vehicle_id == vehicle_id,
        )
    )
    if not link:
        raise HTTPException(status_code=404, detail="Vehicle not linked to household")
    await db.delete(link)
    await db.flush()
    # Decision (A10): when the last vehicle is unlinked, delete the household + members.
    remaining = await db.scalar(
        select(HouseholdVehicle).where(HouseholdVehicle.household_id == household_id)
    )
    if remaining is None:
        for m in (await db.scalars(
            select(HouseholdMember).where(HouseholdMember.household_id == household_id)
        )).all():
            await _purge_member_prefs(db, m.user_id, household_id)
        await db.execute(HouseholdMember.__table__.delete().where(HouseholdMember.household_id == household_id))
        await db.execute(Household.__table__.delete().where(Household.id == household_id))
    await db.commit()


@router.post("/{household_id}/members", status_code=status.HTTP_202_ACCEPTED)
async def invite_household_member(
    household_id: str,
    payload: dict,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    _limited: User = Depends(require_household_invite_rate_limit),
) -> dict:
    """Generic 202: never discloses whether the account exists (A4)."""
    _require_enabled()
    await _require_paid_garage(user)
    household = await db.get(Household, household_id)
    if not household:
        raise HTTPException(status_code=202, detail="If an account exists, an invite has been created.")
    await _require_owner(db, household, user)

    email = (payload.get("email") or "").strip().lower()
    invitee = await db.scalar(select(User).where(User.email == email))
    # Unknown email / self / duplicate pending or accepted membership: no row
    # created (or no-op), same generic 202 either way (A4).
    if invitee is None or invitee.id == user.id:
        await db.commit()
        return {"message": "If an account exists, an invite has been created."}
    existing = await db.scalar(
        select(HouseholdMember).where(
            HouseholdMember.household_id == household_id,
            HouseholdMember.user_id == invitee.id,
        )
    )
    if existing is not None:
        await db.commit()
        return {"message": "If an account exists, an invite has been created."}
    db.add(HouseholdMember(
        household_id=household_id, user_id=invitee.id, role="viewer", status="pending",
    ))
    await db.commit()
    return {"message": "If an account exists, an invite has been created."}


@router.get("/{household_id}/members", response_model=list[HouseholdMemberOut])
async def list_household_members(
    household_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[HouseholdMemberOut]:
    _require_enabled()
    household = await db.get(Household, household_id)
    if not household:
        raise HTTPException(status_code=404, detail="Household not found")
    is_owner = household.owner_user_id == user.id
    is_member = await db.scalar(
        select(HouseholdMember).where(
            HouseholdMember.household_id == household_id,
            HouseholdMember.user_id == user.id,
        )
    )
    if not is_owner and not is_member:
        raise HTTPException(status_code=404, detail="Household not found")

    members = list((await db.scalars(
        select(HouseholdMember).where(HouseholdMember.household_id == household_id)
        .order_by(HouseholdMember.status, HouseholdMember.created_at)
    )).all())
    out: list[HouseholdMemberOut] = []
    for m in members:
        member_user = await db.get(User, m.user_id)
        if not member_user:
            continue
        out.append(HouseholdMemberOut(
            user_id=m.user_id,
            display_name=member_user.display_name,
            role=m.role,
            status=m.status,
            accepted_at=m.accepted_at,
        ))
    return out


@router.delete("/{household_id}/members/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_household_member(
    household_id: str,
    member_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> None:
    """Owner removes a member; a member may delete their own row (leave)."""
    _require_enabled()
    household = await db.get(Household, household_id)
    if not household:
        raise HTTPException(status_code=404, detail="Household not found")
    member = await db.get(HouseholdMember, member_id)
    if not member or member.household_id != household_id:
        raise HTTPException(status_code=404, detail="Member not found")
    is_owner = household.owner_user_id == user.id
    if not is_owner and member.user_id != user.id:
        raise HTTPException(status_code=404, detail="Member not found")
    # Purge prefs for household vehicles (AC5).
    await _purge_member_prefs(db, member.user_id, household_id)
    await db.execute(HouseholdMember.__table__.delete().where(HouseholdMember.id == member_id))
    await db.commit()


@router.post("/invites/{member_id}/deny", status_code=status.HTTP_204_NO_CONTENT)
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


@router.get("/{household_id}/export")
async def export_household(
    household_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    """Owner-only privacy-safe household ZIP (AC6).
    Owner: 200. Viewer/member-not-owner: 403. Non-member: 404 (never
    disclose household existence to strangers)."""
    _require_enabled()
    household = await db.get(Household, household_id)
    if not household:
        raise HTTPException(status_code=404, detail="Household not found")
    if household.owner_user_id != user.id:
        is_member = await db.scalar(
            select(HouseholdMember)
            .where(HouseholdMember.household_id == household_id,
                   HouseholdMember.user_id == user.id)
        )
        if is_member is None:
            raise HTTPException(status_code=404, detail="Household not found")
        raise HTTPException(status_code=403, detail="Only the household owner can export.")
    zip_bytes = await build_household_export(db, user.id, household_id)
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="household-{household_id}.zip"'},
    )


@router.get("/{household_id}/dashboard", response_model=DashboardOut)
async def household_dashboard(
    household_id: str,
    from_: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> DashboardOut:
    _require_enabled()
    household = await db.get(Household, household_id)
    if not household:
        raise HTTPException(status_code=404, detail="Household not found")
    is_owner = household.owner_user_id == user.id
    is_member = await db.scalar(
        select(HouseholdMember).where(
            HouseholdMember.household_id == household_id,
            HouseholdMember.user_id == user.id,
        )
    )
    if not is_owner and not is_member:
        raise HTTPException(status_code=404, detail="Household not found")

    from_date = _parse_date(from_)
    to_date = _parse_date(to)
    vehicle_ids = list((await db.scalars(
        select(HouseholdVehicle.vehicle_id).where(HouseholdVehicle.household_id == household_id)
    )).all())

    agg = await compute_household_analytics(db, vehicle_ids, from_date, to_date)
    vehicles_out = []
    for vehicle_id, data in zip(vehicle_ids, agg["per_vehicle"]):
        vehicle = await db.get(Vehicle, vehicle_id)
        vehicles_out.append({
            "vehicle_id": vehicle_id,
            "nickname": vehicle.nickname if vehicle else vehicle_id,
            "fuel": round(data["fuel_total"], 2),
            "service": round(data["service_total"], 2),
            "mods": round(data["mod_total"], 2),
            "tco": round(data["tco"], 2),
        })

    totals = agg["totals"]
    return DashboardOut(
        totals={
            "fuel": round(totals["fuel"], 2),
            "service": round(totals["service"], 2),
            "mods": round(totals["mod"], 2),
            "tco": round(totals["tco"], 2),
            "total_km": round(totals["total_km"], 1),
        },
        monthly=[
            {"month": b["month"], "fuel": round(b["fuel"], 2),
             "service": round(b["service"], 2), "mod": round(b["mod"], 2)}
            for b in agg["monthly"]
        ],
        vehicles=vehicles_out,
    )


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date (expected YYYY-MM-DD)")
