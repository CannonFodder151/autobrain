"""Household (multi-vehicle) sharing models (AUT-404).

Additive, reversible; no backfill. Rollback drops the three tables.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base

def _uuid() -> str:
    return str(uuid.uuid4())


class Household(Base):
    """A household grouping vehicles owned by a single account (the owner).

    v1 single-owner invariant: households.owner_user_id is the manager of
    members and the owner of every linked vehicle. Members rows only ever
    carry role "viewer"; the household owner is implied and not stored as a
    member row.
    """

    __tablename__ = "households"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    owner_user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id"), index=True, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class HouseholdMember(Base):
    """A member of a household. role "viewer" in v1; status pending/accepted.

    UNIQUE(household_id, user_id) prevents duplicate memberships. The
    household owner is implied (households.owner_user_id) and is not stored
    as a member row.
    """

    __tablename__ = "household_members"
    __table_args__ = (
        UniqueConstraint("household_id", "user_id", name="uq_household_member"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    household_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("households.id", ondelete="CASCADE"),
        index=True,
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id"), index=True
    )
    role: Mapped[str] = mapped_column(String(16), default="viewer")
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending/accepted
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class HouseholdVehicle(Base):
    """A vehicle linked to a household. One household per vehicle in v1
    (UNIQUE vehicle_id); owned by the household owner (single-owner invariant).
    """

    __tablename__ = "household_vehicles"
    __table_args__ = (
        UniqueConstraint("vehicle_id", name="uq_household_vehicle"),
        UniqueConstraint("household_id", "vehicle_id", name="uq_household_vehicle_link"),
    )

    household_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("households.id", ondelete="CASCADE"),
        index=True,
        primary_key=True,
    )
    vehicle_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("vehicles.id"), index=True, primary_key=True
    )
    added_by_user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
