"""Add charge_sessions table (AUT-459).

First-class electricity/charging log storage for EV/PHEV parity with
fuel_logs. Guarded so a create_all-built DB already carrying the table is a
no-op.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "aut459_charge_sessions"
down_revision: Union[str, Sequence[str], None] = "aut1568obd"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    try:
        return name in sa.inspect(op.get_bind()).get_table_names()
    except Exception:
        return False


def upgrade() -> None:
    if _has_table("charge_sessions"):
        return
    op.create_table(
        "charge_sessions",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("vehicle_id", sa.String(length=36), sa.ForeignKey("vehicles.id"), nullable=False),
        sa.Column("charge_date", sa.Date(), nullable=False),
        sa.Column("odometer_km", sa.Integer(), nullable=False),
        sa.Column("kwh", sa.Float(), nullable=False),
        sa.Column("price_per_kwh", sa.Float(), nullable=False),
        sa.Column("total_cost", sa.Float(), nullable=False),
        sa.Column("is_full_charge", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("notes", sa.String(length=500), nullable=True),
        sa.Column("distance_km", sa.Float(), nullable=True),
        sa.Column("km_per_kwh", sa.Float(), nullable=True),
        sa.Column("cost_per_km", sa.Float(), nullable=True),
        sa.Column("receipt_id", sa.String(length=36), sa.ForeignKey("receipts.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_charge_sessions_vehicle_id", "charge_sessions", ["vehicle_id"])
    op.create_index("ix_charge_sessions_charge_date", "charge_sessions", ["charge_date"])


def downgrade() -> None:
    if not _has_table("charge_sessions"):
        return
    op.drop_table("charge_sessions")
