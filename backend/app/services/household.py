"""Household multi-vehicle sharing business logic (AUT-404).

Single-owner invariant (A1): households.owner_user_id is the manager of
members and the owner of every linked vehicle. Members rows only ever carry
role "viewer"; the household owner is implied and not stored as a member row.
"""

from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.household import Household, HouseholdMember, HouseholdVehicle
from app.models.share import VehicleShare
from app.models.user import User
from app.models.vehicle import Vehicle
from app.services.billing import PLANS

GARAGE_PLAN = "garage"


def _require_garage(user: User) -> None:
    """Household create/add-member/add-vehicle require a paid Garage plan (A3)."""
    if user.free_account or user.max_vehicles < PLANS[GARAGE_PLAN]["max_vehicles"]:
        raise HTTPException(
            status_code=403,
            detail="Household features require a Garage plan. Upgrade to enable them.",
        )


async def _get_household(db: AsyncSession, household_id: str) -> Household:
    household = await db.get(Household, household_id)
    if not household:
        raise HTTPException(status_code=404, detail="Household not found")
    return household


async def _require_owner(household: Household, user: User) -> None:
    if household.owner_user_id != user.id:
        raise HTTPException(status_code=403, detail="Only the household owner can do that.")


async def create_household(db: AsyncSession, user: User, name: str) -> Household:
    _require_garage(user)
    household = Household(name=name, owner_user_id=user.id)
    db.add(household)
    await db.commit()
    await db.refresh(household)
    return household


async def list_households(db: AsyncSession, user: User) -> list[Household]:
    """Households the user owns or is an accepted member of."""
    owned = list(
        (
            await db.scalars(
                select(Household).where(Household.owner_user_id == user.id).order_by(
                    Household.created_at.desc()
                )
            )
        ).all()
    )
    member_rows = list(
        (
            await db.scalars(
                select(HouseholdMember.household_id).where(
                    HouseholdMember.user_id == user.id,
                    HouseholdMember.status == "accepted",
                )
            )
        ).all()
    )
    if not member_rows:
        return owned
    member_households = list(
        (
            await db.scalars(
                select(Household).where(
                    Household.id.in_(member_rows),
                    Household.owner_user_id != user.id,
                ).order_by(Household.created_at.desc())
            )
        ).all()
    )
    return owned + member_households


async def rename_household(db: AsyncSession, household: Household, user: User, name: str) -> Household:
    _require_owner(household, user)
    household.name = name
    await db.commit()
    await db.refresh(household)
    return household


async def delete_household(db: AsyncSession, household: Household, user: User) -> None:
    """Owner deletes a household: removes members + vehicle links, vehicles untouched."""
    _require_owner(household, user)
    vehicle_ids = list(
        (
            await db.scalars(
                select(HouseholdVehicle.vehicle_id).where(
                    HouseholdVehicle.household_id == household.id
                )
            )
        ).all()
    )
    if vehicle_ids:
        await db.execute(delete(VehicleShare).where(VehicleShare.vehicle_id.in_(vehicle_ids)))
        from app.models.notification import NotificationPreference

        await db.execute(
            delete(NotificationPreference).where(
                NotificationPreference.vehicle_id.in_(vehicle_ids),
                NotificationPreference.user_id.in_(
                    select(HouseholdMember.user_id).where(
                        HouseholdMember.household_id == household.id
                    )
                ),
            )
        )
    await db.execute(delete(HouseholdVehicle).where(HouseholdVehicle.household_id == household.id))
    await db.execute(delete(HouseholdMember).where(HouseholdMember.household_id == household.id))
    await db.delete(household)
    await db.commit()


async def add_vehicle(db: AsyncSession, household: Household, vehicle_id: str, user: User) -> HouseholdVehicle:
    """Link an owned vehicle to the household (single-owner invariant A1)."""
    _require_owner(household, user)
    vehicle = await db.get(Vehicle, vehicle_id)
    if not vehicle:
        raise HTTPException(status_code=404, detail="Vehicle not found")
    if vehicle.user_id != household.owner_user_id or vehicle.user_id != user.id:
        raise HTTPException(status_code=403, detail="Only the household owner can link their own vehicles.")
    existing = await db.scalar(select(HouseholdVehicle).where(HouseholdVehicle.vehicle_id == vehicle_id))
    if existing:
        raise HTTPException(status_code=409, detail="Vehicle is already in a household.")
    link = HouseholdVehicle(household_id=household.id, vehicle_id=vehicle_id, added_by_user_id=user.id)
    db.add(link)
    await db.commit()
    await db.refresh(link)
    return link


async def remove_vehicle(db: AsyncSession, household: Household, vehicle_id: str, user: User) -> None:
    _require_owner(household, user)
    link = await db.scalar(
        select(HouseholdVehicle).where(
            HouseholdVehicle.household_id == household.id,
            HouseholdVehicle.vehicle_id == vehicle_id,
        )
    )
    if not link:
        raise HTTPException(status_code=404, detail="Vehicle not in household")
    await db.delete(link)
    from app.models.notification import NotificationPreference

    await db.execute(
        delete(NotificationPreference).where(
            NotificationPreference.vehicle_id == vehicle_id,
            NotificationPreference.user_id.in_(
                select(HouseholdMember.user_id).where(
                    HouseholdMember.household_id == household.id
                )
            ),
        )
    )
    await db.commit()


async def invite_member(db: AsyncSession, household: Household, email: str, user: User) -> HouseholdMember | None:
    """Invite an existing account as viewer (A4).

    Returns the created pending member, or None when no row should be created
    (unknown email, self-invite, or duplicate pending/accepted membership) so
    the response stays a generic 202 and never discloses account existence.
    """
    _require_owner(household, user)
    email = email.strip().lower()
    invitee = await db.scalar(select(User).where(User.email == email))
    if not invitee or invitee.id == user.id:
        return None
    existing = await db.scalar(
        select(HouseholdMember).where(
            HouseholdMember.household_id == household.id,
            HouseholdMember.user_id == invitee.id,
        )
    )
    if existing:
        return None  # duplicate pending/accepted -> no-op
    member = HouseholdMember(household_id=household.id, user_id=invitee.id, role="viewer", status="pending")
    db.add(member)
    await db.commit()
    await db.refresh(member)
    return member


async def list_members(db: AsyncSession, household: Household, user: User) -> list[dict]:
    """Members of a household. Emails only exposed to the owner."""
    rows = list(
        (
            await db.execute(
                select(HouseholdMember, User)
                .join(User, User.id == HouseholdMember.user_id)
                .where(HouseholdMember.household_id == household.id)
                .order_by(HouseholdMember.created_at.desc())
            )
        ).all()
    )
    out = []
    for m, u in rows:
        entry = {
            "id": m.id,
            "user_id": u.id,
            "display_name": u.display_name,
            "role": m.role,
            "status": m.status,
        }
        if household.owner_user_id == user.id:
            entry["email"] = u.email
        out.append(entry)
    return out


async def accept_invite(db: AsyncSession, member: HouseholdMember, user: User) -> HouseholdMember:
    """Accept a pending household invite (invitee only).

    Dual-grant (A2): accepting a household viewer invite revokes any legacy
    accepted share the user holds on household vehicles.
    """
    if member.user_id != user.id:
        raise HTTPException(status_code=404, detail="Invite not found")
    if member.status != "pending":
        raise HTTPException(status_code=409, detail="Invite already resolved")
    member.status = "accepted"
    member.accepted_at = datetime.now(timezone.utc)
    vehicle_ids = list(
        (
            await db.scalars(
                select(HouseholdVehicle.vehicle_id).where(
                    HouseholdVehicle.household_id == member.household_id
                )
            )
        ).all()
    )
    if vehicle_ids:
        await db.execute(
            delete(VehicleShare).where(
                VehicleShare.vehicle_id.in_(vehicle_ids),
                VehicleShare.invitee_user_id == user.id,
                VehicleShare.status == "accepted",
            )
        )
    await db.commit()
    await db.refresh(member)
    return member


async def deny_invite(db: AsyncSession, member: HouseholdMember, user: User) -> None:
    """Deny a pending household invite (invitee only); removes the row."""
    if member.user_id != user.id:
        raise HTTPException(status_code=404, detail="Invite not found")
    if member.status != "pending":
        raise HTTPException(status_code=409, detail="Invite already resolved")
    await db.delete(member)
    await db.commit()


async def remove_member(db: AsyncSession, household: Household, member_id: str, user: User) -> None:
    """Owner removes a member, or a member leaves (self-delete)."""
    member = await db.get(HouseholdMember, member_id)
    if not member or member.household_id != household.id:
        raise HTTPException(status_code=404, detail="Member not found")
    if member.user_id != user.id:
        _require_owner(household, user)
    from app.models.notification import NotificationPreference

    vehicle_ids = list(
        (
            await db.scalars(
                select(HouseholdVehicle.vehicle_id).where(
                    HouseholdVehicle.household_id == household.id
                )
            )
        ).all()
    )
    if vehicle_ids:
        await db.execute(
            delete(NotificationPreference).where(
                NotificationPreference.vehicle_id.in_(vehicle_ids),
                NotificationPreference.user_id == member.user_id,
            )
        )
    await db.delete(member)
    await db.commit()
