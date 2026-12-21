"""Household (multi-vehicle) model.

A household groups the owner's vehicles; members are invitees who become
read-only viewers. Single-owner invariant A1: the household owner owns every
linked vehicle and manages members. Members are stored with role "viewer" only;
the owner is implied by ``households.owner_user_id`` and never stored as a
member row (PRD §5, A1).
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


def _uuid() -> str:
    return str(uuid.uuid4())


class Household(Base):
    __tablename__ = "households"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(120))
    owner_user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class HouseholdMember(Base):
    """An invited viewer of a household (or, for the invitee, their pending state).

    role is always "viewer" in v1; status is "pending"/"accepted"/left-by-user
    removed rows. ``accepted_at`` is set when accepted. UNIQUE(household_id,
    user_id) prevents duplicate invites/membership (PRD A4, §5).
    """

    __tablename__ = "household_members"
    __table_args__ = (
        UniqueConstraint("household_id", "user_id", name="uq_household_member"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    household_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("households.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), index=True)
    role: Mapped[str] = mapped_column(String(16), default="viewer")  # viewer only in v1
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending/accepted
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class HouseholdVehicle(Base):
    """Links a household to one of its owner's vehicles.

    UNIQUE(vehicle_id) keeps one household per vehicle in v1; invariants are
    enforced in the service layer (vehicle.user_id == household.owner_user_id).
    """

    __tablename__ = "household_vehicles"
    __table_args__ = (UniqueConstraint("vehicle_id", name="uq_household_vehicle"),)

    household_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("households.id", ondelete="CASCADE"), primary_key=True
    )
    vehicle_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    added_by_user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
