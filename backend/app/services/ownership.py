"""Shared vehicle ownership logic for api/v1 routes.

Extracted from vehicles.py so every vehicle-scoped router enforces the same
ownership, sharing and entitlement rules without duplicating them.
"""

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.fuel import FuelLog
from app.models.household import HouseholdMember, HouseholdVehicle
from app.models.share import VehicleShare
from app.models.user import User
from app.models.vehicle import Vehicle


async def get_owned_vehicle(db: AsyncSession, vehicle_id: str, user: User) -> Vehicle:
    vehicle = await db.get(Vehicle, vehicle_id)
    if not vehicle or vehicle.user_id != user.id:
        raise HTTPException(status_code=404, detail="Vehicle not found")
    return vehicle


async def _is_household_viewer(db: AsyncSession, vehicle_id: str, user: User) -> bool:
    if not settings.HOUSEHOLDS_ENABLED:
        return False
    return await db.scalar(
        select(HouseholdVehicle.id)
        .join(
            HouseholdMember,
            (HouseholdMember.household_id == HouseholdVehicle.household_id)
            & (HouseholdMember.user_id == user.id)
            & (HouseholdMember.status == "accepted"),
        )
        .where(HouseholdVehicle.vehicle_id == vehicle_id)
    ) is not None


async def get_accessible_vehicle(db: AsyncSession, vehicle_id: str, user: User) -> Vehicle:
    """Return a vehicle the user owns, has an accepted legacy share on, or is
    an accepted household viewer of. 404 otherwise."""
    vehicle = await db.get(Vehicle, vehicle_id)
    if not vehicle:
        raise HTTPException(status_code=404, detail="Vehicle not found")
    if vehicle.user_id == user.id:
        return vehicle
    if await _is_household_viewer(db, vehicle_id, user):
        return vehicle
    share = await db.scalar(
        select(VehicleShare).where(
            VehicleShare.vehicle_id == vehicle_id,
            VehicleShare.invitee_user_id == user.id,
            VehicleShare.status == "accepted",
        )
    )
    if share is None:
        raise HTTPException(status_code=404, detail="Vehicle not found")
    return vehicle


async def resolve_vehicle_access(
    db: AsyncSession, vehicle_id: str, user: User
) -> tuple[str | None, Vehicle | None]:
    """Resolve the access tier for `user` on `vehicle_id`.

    Returns (tier, vehicle) where tier is one of "owner", "household_viewer",
    "legacy_share", or None (non-member -> 404). Precedence: owner >
    household_viewer > legacy_share. Household viewer is withheld when the
    flag is off.
    """
    vehicle = await db.get(Vehicle, vehicle_id)
    if not vehicle:
        return None, None
    if vehicle.user_id == user.id:
        return "owner", vehicle
    if settings.HOUSEHOLDS_ENABLED and await _is_household_viewer(db, vehicle_id, user):
        return "household_viewer", vehicle
    share = await db.scalar(
        select(VehicleShare).where(
            VehicleShare.vehicle_id == vehicle_id,
            VehicleShare.invitee_user_id == user.id,
            VehicleShare.status == "accepted",
        )
    )
    if share is not None:
        return "legacy_share", vehicle
    return None, None


async def require_vehicle_write(
    db: AsyncSession, vehicle_id: str, user: User
) -> Vehicle:
    """Write gate for vehicle-scoped mutating routes.

    Admits the owner and an accepted legacy shareholder. Returns the vehicle.
    Raises 404 when the user is not a member at all, 403 when the user is a
    household viewer (read-only) - so a viewer can never mutate via a
    vehicle-scoped route.
    """
    tier, vehicle = await resolve_vehicle_access(db, vehicle_id, user)
    if vehicle is None:
        raise HTTPException(status_code=404, detail="Vehicle not found")
    if tier not in ("owner", "legacy_share"):
        raise HTTPException(
            status_code=403,
            detail="Read-only household viewer cannot modify this vehicle.",
        )
    return vehicle


async def effective_feature_owner(db: AsyncSession, vehicle: Vehicle, user: User) -> User:
    """The account whose plan gates a vehicle's features (the owner for shared cars)."""
    if vehicle.user_id == user.id:
        return user
    owner = await db.get(User, vehicle.user_id)
    return owner or user


async def require_ai_vehicle(
    db: AsyncSession, vehicle: Vehicle, user: User
) -> None:
    """AI entitlement for a vehicle-scoped call follows the owner's plan."""
    if user.role == "demo":
        raise HTTPException(
            status_code=403,
            detail="AI features are disabled on the demo account.",
        )
    owner = await effective_feature_owner(db, vehicle, user)
    if owner.free_account:
        raise HTTPException(
            status_code=403,
            detail="AI features are disabled on the free plan. Upgrade to enable them.",
        )


async def require_logbook_enabled(vehicle: Vehicle) -> None:
    """Digital logbook is disabled on club-reg vehicles (product rule [PR-1]):
    Victoria requires the physical VicRoads club log book, so no trip rows may
    be written for club-reg cars — from any source (app or dongle)."""
    if vehicle.club_reg:
        raise HTTPException(
            status_code=403,
            detail=(
                "This vehicle is club-registered — the digital logbook is "
                "disabled (Victoria requires the physical VicRoads club log book)."
            ),
        )


async def clear_primary(db: AsyncSession, user: User) -> None:
    await db.execute(
        Vehicle.__table__.update()
        .where(Vehicle.user_id == user.id)
        .values(is_primary=False)
    )


async def sync_odometer_from_fuel(db: AsyncSession, vehicle: Vehicle) -> Vehicle:
    """Backfill odometer from fuel logs only when the vehicle has none set.

    Manual edits to `odometer_km` are authoritative and are never overridden by
    fuel data (a user may correct the clock after a gap in logging).
    """
    if vehicle.odometer_km:
        return vehicle
    latest = await db.scalar(
        select(FuelLog)
        .where(FuelLog.vehicle_id == vehicle.id)
        .order_by(FuelLog.odometer_km.desc())
    )
    if latest and latest.odometer_km > 0:
        vehicle.odometer_km = latest.odometer_km
    return vehicle


async def get_selected_vehicle(db: AsyncSession, user: User) -> Vehicle | None:
    """Return the user's currently selected vehicle if it is still accessible."""
    if not user.selected_vehicle_id:
        return None
    try:
        return await get_accessible_vehicle(db, user.selected_vehicle_id, user)
    except HTTPException:
        # Selection points at a vehicle the user can no longer access — clear it.
        user.selected_vehicle_id = None
        await db.commit()
        return None


async def set_selected_vehicle(db: AsyncSession, user: User, vehicle_id: str | None) -> Vehicle | None:
    """Set (or clear) the user's selected vehicle. Validates access."""
    if vehicle_id is None:
        user.selected_vehicle_id = None
        await db.commit()
        return None
    vehicle = await get_accessible_vehicle(db, vehicle_id, user)
    user.selected_vehicle_id = vehicle.id
    await db.commit()
    return vehicle


async def resolve_active_vehicle(db: AsyncSession, user: User) -> Vehicle | None:
    """Resolve the effective active vehicle: selected → primary → first owned → first accessible."""
    vehicle = await get_selected_vehicle(db, user)
    if vehicle is not None:
        return vehicle
    owned = list((await db.scalars(
        select(Vehicle).where(Vehicle.user_id == user.id).order_by(Vehicle.created_at.desc())
    )).all())
    if owned:
        primary = next((v for v in owned if v.is_primary), None)
        vehicle = primary or owned[0]
        user.selected_vehicle_id = vehicle.id
        await db.commit()
        return vehicle
    # Fallback to a shared (accepted) vehicle.
    shared = (await db.execute(
        select(Vehicle).join(VehicleShare, VehicleShare.vehicle_id == Vehicle.id)
        .where(VehicleShare.invitee_user_id == user.id, VehicleShare.status == "accepted")
        .order_by(Vehicle.created_at.desc()).limit(1)
    )).scalar_one_or_none()
    if shared is not None:
        user.selected_vehicle_id = shared.id
        await db.commit()
        return shared
    return None
