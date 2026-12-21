"""User notification preferences and delivery log."""

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


def _uuid() -> str:
    return str(uuid.uuid4())


class NotificationPreference(Base):
    """Per-user notification settings.

    One row per (user, vehicle). ``vehicle_id`` is nullable so a single
    user-global row (used by vehicle-independent alerts such as servo-spy fuel
    price moves, AUT-1859) can exist. ``uq_notif_user_vehicle`` covers
    per-vehicle rows; the partial ``uq_notif_user_global`` index enforces at
    most one user-global row.
    """

    __tablename__ = "notification_preferences"
    __table_args__ = (
        UniqueConstraint("user_id", "vehicle_id", name="uq_notif_user_vehicle"),
        Index(
            "uq_notif_user_global",
            "user_id",
            unique=True,
            postgresql_where=text("vehicle_id IS NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), index=True)
    vehicle_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("vehicles.id"), index=True, nullable=True
    )

    push_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    email_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    discord_enabled: Mapped[bool] = mapped_column(Boolean, default=False)

    # Service-due triggers: alert when next service is within this many days
    # OR within this many km of the vehicle's current odometer.
    service_due_days: Mapped[int] = mapped_column(Integer, default=7)
    service_due_km: Mapped[int] = mapped_column(Integer, default=500)

    # Fuel-driven trigger: alert when the vehicle has travelled this many km
    # since the last logged fuel fill (encourages logging / shows gaps).
    fuel_gap_km: Mapped[int] = mapped_column(Integer, default=0)  # 0 = disabled

    # Rego expiry trigger: alert when registration expires within N days.
    # Premium-only setting evaluated by the daily sweep (AUT-2416).
    rego_expiry_days: Mapped[int] = mapped_column(Integer, default=0)  # 0 = disabled

    # Reminder repeat cadence: 0 = once per cycle (one-shot), >0 = repeat
    # every N days while the service is still due. Bound 0..90.
    service_reminder_repeat_days: Mapped[int] = mapped_column(Integer, default=0)  # 0 = once per cycle

    discord_webhook_url: Mapped[str | None] = mapped_column(Text)
    fcm_token: Mapped[str | None] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class NotificationDelivery(Base):
    """Tracks which notifications have been sent (dedupe per scope + kind).

    Vehicle alerts dedupe on (vehicle_id, kind, cycle_key); cycle_key is NULL
    for legacy rows (pre-AUT-1658) which keep the old one-shot-per-kind
    behaviour via a partial unique index. User-global alerts (e.g. servo-spy
    fuel moves, AUT-1859) dedupe on (user_id, kind) via the partial
    ``uq_notif_delivery_user_kind`` index (only rows with vehicle_id IS NULL).
    ``last_sent_at`` tracks when the last delivery in a cycle was sent, used
    for repeat cadence (service_reminder_repeat_days).
    """

    __tablename__ = "notification_deliveries"
    __table_args__ = (
        UniqueConstraint("vehicle_id", "kind", "cycle_key", name="uq_notif_delivery_vehicle_kind_cycle"),
        Index(
            "uq_notif_delivery_legacy_vehicle_kind",
            "vehicle_id",
            "kind",
            unique=True,
            postgresql_where=text("cycle_key IS NULL"),
        ),
        Index(
            "uq_notif_delivery_user_kind",
            "user_id",
            "kind",
            unique=True,
            postgresql_where=text("vehicle_id IS NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    vehicle_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("vehicles.id"), index=True, nullable=True
    )
    user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id"), index=True, nullable=True
    )
    kind: Mapped[str] = mapped_column(String(255))  # service_due_days / service_due_km / fuel_gap / fuel_price:* / charging_price:*
    cycle_key: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    last_sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    channels: Mapped[str] = mapped_column(String(100), default="email")  # comma-separated
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
