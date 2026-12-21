"""add service_reminder_repeat_days + cycle_key for cycle-aware reminder dedupe (AUT-1658)

Adds:
- notification_preferences.service_reminder_repeat_days (int, default 0, bound 0..90)
  0 = once per cycle (one-shot, current behaviour); >0 = repeat interval while due.
- notification_deliveries.cycle_key (nullable) — keys new deliveries by
  kind + service/cycle id so a new cycle can re-alert while preventing
  duplicates within a cycle/cadence interval.
- notification_deliveries.last_sent_at (nullable) — tracks last delivery time
  for repeat cadence gating.
- Replaces uq_notif_delivery_vehicle_kind (vehicle_id, kind) with
  uq_notif_delivery_vehicle_kind_cycle (vehicle_id, kind, cycle_key) plus a
  partial unique index for legacy rows (cycle_key IS NULL) so pre-existing
  rows keep one-shot-per-kind semantics.

Legacy rows are NOT deleted or backfilled; cycle_key NULL means legacy.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "aut1658_reminder_cycle"
down_revision: Union[str, Sequence[str], None] = "aut995_technician_invoice"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "notification_preferences",
        sa.Column(
            "service_reminder_repeat_days",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )
    op.add_column(
        "notification_deliveries",
        sa.Column("cycle_key", sa.String(length=120), nullable=True),
    )
    op.add_column(
        "notification_deliveries",
        sa.Column("last_sent_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_notification_deliveries_cycle_key",
        "notification_deliveries",
        ["cycle_key"],
        unique=False,
    )
    op.drop_constraint(
        "uq_notif_delivery_vehicle_kind",
        "notification_deliveries",
        type_="unique",
    )
    op.create_unique_constraint(
        "uq_notif_delivery_vehicle_kind_cycle",
        "notification_deliveries",
        ["vehicle_id", "kind", "cycle_key"],
    )
    op.create_index(
        "uq_notif_delivery_legacy_vehicle_kind",
        "notification_deliveries",
        ["vehicle_id", "kind"],
        unique=True,
        postgresql_where=sa.text("cycle_key IS NULL"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_notif_delivery_legacy_vehicle_kind",
        table_name="notification_deliveries",
        postgresql_where=sa.text("cycle_key IS NULL"),
    )
    op.drop_constraint(
        "uq_notif_delivery_vehicle_kind_cycle",
        "notification_deliveries",
        type_="unique",
    )
    op.create_unique_constraint(
        "uq_notif_delivery_vehicle_kind",
        "notification_deliveries",
        ["vehicle_id", "kind"],
    )
    op.drop_index(
        "ix_notification_deliveries_cycle_key",
        table_name="notification_deliveries",
    )
    op.drop_column("notification_deliveries", "last_sent_at")
    op.drop_column("notification_deliveries", "cycle_key")
    op.drop_column("notification_preferences", "service_reminder_repeat_days")
