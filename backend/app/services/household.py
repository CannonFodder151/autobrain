"""Household sharing service layer.

PRD AUT-404 §5: a household groups an owner's vehicles under a single name so
invited viewers can see a shared, read-only cost/maintenance dashboard. Only
the household owner may write (create/rename/delete/link vehicles/invite);
members are `viewer`-role and read-only.
"""

from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.fuel import FuelLog
from app.models.household import (
    Household,
    HouseholdInvite,
    HouseholdMember,
    HouseholdVehicle,
)
from app.models.mod import Modification
from app.models.service import ServiceRecord
from app.models.user import User
from app.models.vehicle import Vehicle


async def _require_owner(db: AsyncSession, household: Household, user_id: str) -> None:
    if household.owner_user_id != user_id:
        raise HTTPException(status_code=403, detail="Only the household owner can do that")


async def list_user_households(db: AsyncSession, user: User) -> list[Household]:
    rows = await db.scalars(
        select(Household)
        .where(Household.owner_user_id == user.id)
        .order_by(Household.created_at.desc())
    )
    return list(rows)


async def get_household(db: AsyncSession, household_id: str) -> Household | None:
    return await db.get(Household, household_id)


async def create_household(db: AsyncSession, user: User, name: str) -> Household:
    household = Household(owner_user_id=user.id, name=name)
    db.add(household)
    await db.commit()
    await db.refresh(household)
    return household


async def rename_household(db: AsyncSession, household: Household, user: User, name: str) -> Household:
    await _require_owner(db, household, user.id)
    household.name = name
    await db.commit()
    await db.refresh(household)
    return household


async def delete_household(db: AsyncSession, household: Household, user: User) -> None:
    await _require_owner(db, household, user.id)
    await db.execute(delete(HouseholdVehicle).where(HouseholdVehicle.household_id == household.id))
    await db.execute(delete(HouseholdMember).where(HouseholdMember.household_id == household.id))
    await db.execute(delete(HouseholdInvite).where(HouseholdInvite.household_id == household.id))
    await db.delete(household)
    await db.commit()


async def _counts(db: AsyncSession, household_id: str) -> tuple[int, int]:
    vc = await db.scalar(
        select(func.count(HouseholdVehicle.id)).where(HouseholdVehicle.household_id == household_id)
    )
    mc = await db.scalar(
        select(func.count(HouseholdMember.id)).where(HouseholdMember.household_id == household_id)
    )
    return int(vc or 0), int(mc or 0)


async def _out(db: AsyncSession, household: Household) -> dict:
    vc, mc = await _counts(db, household.id)
    return {
        "id": household.id,
        "name": household.name,
        "owner_user_id": household.owner_user_id,
        "vehicle_count": vc,
        "member_count": mc,
        "created_at": household.created_at,
        "updated_at": household.updated_at,
    }


async def add_vehicle_to_household(
    db: AsyncSession, household: Household, user: User, vehicle_id: str
) -> dict:
    await _require_owner(db, household, user.id)
    vehicle = await db.get(Vehicle, vehicle_id)
    if not vehicle or vehicle.user_id != user.id:
        raise HTTPException(status_code=404, detail="Vehicle not found")
    existing = await db.scalar(
        select(HouseholdVehicle).where(
            HouseholdVehicle.household_id == household.id,
            HouseholdVehicle.vehicle_id == vehicle_id,
        )
    )
    if existing:
        raise HTTPException(status_code=409, detail="Vehicle already in household")
    link = HouseholdVehicle(household_id=household.id, vehicle_id=vehicle_id)
    db.add(link)
    await db.commit()
    return await _out(db, household)


async def remove_vehicle_from_household(
    db: AsyncSession, household: Household, user: User, vehicle_id: str
) -> None:
    await _require_owner(db, household, user.id)
    link = await db.scalar(
        select(HouseholdVehicle).where(
            HouseholdVehicle.household_id == household.id,
            HouseholdVehicle.vehicle_id == vehicle_id,
        )
    )
    if link is None:
        raise HTTPException(status_code=404, detail="Vehicle not in household")
    await db.delete(link)
    await db.commit()


async def list_members(db: AsyncSession, household: Household, user: User) -> list[dict]:
    await _require_owner(db, household, user.id)
    rows = await db.execute(
        select(HouseholdMember, User)
        .join(User, User.id == HouseholdMember.user_id)
        .where(HouseholdMember.household_id == household.id)
        .order_by(HouseholdMember.created_at.desc())
    )
    return [
        {
            "id": m.id,
            "user_id": m.user_id,
            "display_name": u.display_name,
            "role": m.role,
            "status": m.status,
            "accepted_at": m.accepted_at,
        }
        for m, u in rows.all()
    ]


async def invite_member(
    db: AsyncSession, household: Household, user: User, email: str, role: str
) -> dict:
    await _require_owner(db, household, user.id)
    existing = await db.scalar(
        select(HouseholdInvite).where(
            HouseholdInvite.household_id == household.id,
            HouseholdInvite.email == email,
            HouseholdInvite.status == "pending",
        )
    )
    if existing:
        raise HTTPException(status_code=409, detail="Invite already pending for this email")
    invitee = await db.scalar(select(User).where(User.email == email))
    invite = HouseholdInvite(
        household_id=household.id,
        email=email,
        user_id=invitee.id if invitee else None,
        role=role,
        invited_by_user_id=user.id,
    )
    db.add(invite)
    await db.commit()
    await db.refresh(invite)
    return {
        "id": invite.id,
        "household_id": invite.household_id,
        "household_name": household.name,
        "email": invite.email,
        "status": invite.status,
        "invited_by": user.display_name,
        "created_at": invite.created_at,
    }


async def list_invites(db: AsyncSession, user: User) -> list[dict]:
    """Pending invites addressed to the current user (by email or user_id)."""
    rows = await db.execute(
        select(HouseholdInvite, Household)
        .join(Household, Household.id == HouseholdInvite.household_id)
        .where(
            HouseholdInvite.status == "pending",
            (HouseholdInvite.email == user.email) | (HouseholdInvite.user_id == user.id),
        )
        .order_by(HouseholdInvite.created_at.desc())
    )
    out = []
    for invite, household in rows.all():
        inviter = await db.get(User, invite.invited_by_user_id)
        out.append(
            {
                "id": invite.id,
                "household_id": invite.household_id,
                "household_name": household.name,
                "email": invite.email,
                "status": invite.status,
                "invited_by": inviter.display_name if inviter else None,
                "created_at": invite.created_at,
            }
        )
    return out


async def accept_invite(db: AsyncSession, invite: HouseholdInvite, user: User) -> dict:
    if invite.status != "pending":
        raise HTTPException(status_code=409, detail="Invite already actioned")
    # Only the addressed user may accept.
    if invite.user_id and invite.user_id != user.id:
        raise HTTPException(status_code=403, detail="Invite is not for this account")
    if invite.email.lower() != user.email.lower() and invite.user_id != user.id:
        raise HTTPException(status_code=403, detail="Invite is not for this account")
    invite.status = "accepted"
    invite.accepted_at = datetime.now(timezone.utc)
    # Member row only if the invitee has an account.
    if invite.user_id:
        existing = await db.scalar(
            select(HouseholdMember).where(
                HouseholdMember.household_id == invite.household_id,
                HouseholdMember.user_id == invite.user_id,
            )
        )
        if existing is None:
            db.add(
                HouseholdMember(
                    household_id=invite.household_id,
                    user_id=invite.user_id,
                    role=invite.role,
                    status="accepted",
                    accepted_at=invite.accepted_at,
                )
            )
    await db.commit()
    return {
        "id": invite.id,
        "household_id": invite.household_id,
        "household_name": (await db.get(Household, invite.household_id)).name,
        "email": invite.email,
        "status": invite.status,
        "invited_by": (await db.get(User, invite.invited_by_user_id)).display_name,
        "created_at": invite.created_at,
    }


async def deny_invite(db: AsyncSession, invite: HouseholdInvite, user: User) -> None:
    if invite.status != "pending":
        raise HTTPException(status_code=409, detail="Invite already actioned")
    if invite.user_id and invite.user_id != user.id:
        raise HTTPException(status_code=403, detail="Invite is not for this account")
    if invite.email.lower() != user.email.lower() and invite.user_id != user.id:
        raise HTTPException(status_code=403, detail="Invite is not for this account")
    await db.delete(invite)
    await db.commit()


async def remove_member(db: AsyncSession, household: Household, user: User, member_id: str) -> None:
    await _require_owner(db, household, user.id)
    member = await db.get(HouseholdMember, member_id)
    if not member or member.household_id != household.id:
        raise HTTPException(status_code=404, detail="Member not found")
    await db.delete(member)
    await db.commit()


async def household_dashboard(db: AsyncSession, household: Household, from_date, to_date) -> dict:
    """Aggregate spend across household vehicles."""
    vehicle_ids = [
        r[0]
        for r in await db.execute(
            select(HouseholdVehicle.vehicle_id).where(HouseholdVehicle.household_id == household.id)
        )
    ]
    totals = {"fuel": 0.0, "service": 0.0, "mods": 0.0, "tco": 0.0, "total_km": 0.0}
    monthly: dict[str, dict[str, float]] = {}
    vehicles = []
    if vehicle_ids:
        # per-vehicle spend
        for vid in vehicle_ids:
            vehicle = await db.get(Vehicle, vid)
            if not vehicle:
                continue
            # fuel
            fuel_rows = (await db.scalars(
                select(FuelLog).where(FuelLog.vehicle_id == vid)
            )).all()
            fuel_total = sum(f.total_cost for f in fuel_rows)
            # service
            svc_rows = (await db.scalars(
                select(ServiceRecord).where(ServiceRecord.vehicle_id == vid)
            )).all()
            svc_total = sum(s.cost for s in svc_rows)
            # mods
            mod_rows = (await db.scalars(
                select(Modification).where(Modification.vehicle_id == vid)
            )).all()
            mod_total = sum(m.cost for m in mod_rows)
            v_total_km = max((f.odometer_km for f in fuel_rows), default=0) or 0
            vehicles.append(
                {
                    "vehicle_id": vid,
                    "nickname": vehicle.nickname,
                    "fuel": float(fuel_total),
                    "service": float(svc_total),
                    "mods": float(mod_total),
                    "tco": float(fuel_total + svc_total + mod_total),
                }
            )
            totals["fuel"] += fuel_total
            totals["service"] += svc_total
            totals["mods"] += mod_total
            totals["total_km"] += v_total_km
            # monthly aggregation (fuel)
            for f in fuel_rows:
                month = f.fill_date.strftime("%Y-%m")
                m = monthly.setdefault(month, {"fuel": 0.0, "service": 0.0, "mod": 0.0})
                m["fuel"] += f.total_cost
            for s in svc_rows:
                month = s.service_date.strftime("%Y-%m")
                m = monthly.setdefault(month, {"fuel": 0.0, "service": 0.0, "mod": 0.0})
                m["service"] += s.cost
            for mmod in mod_rows:
                month = (mmod.created_at.date() if mmod.created_at else None)
                if month:
                    month = month.strftime("%Y-%m")
                    m = monthly.setdefault(month, {"fuel": 0.0, "service": 0.0, "mod": 0.0})
                    m["mod"] += mmod.cost
    totals["tco"] = totals["fuel"] + totals["service"] + totals["mods"]
    monthly_list = [
        {"month": k, "fuel": v["fuel"], "service": v["service"], "mod": v["mod"]}
        for k, v in sorted(monthly.items())
    ]
    return {
        "totals": totals,
        "monthly": monthly_list,
        "vehicles": vehicles,
    }
