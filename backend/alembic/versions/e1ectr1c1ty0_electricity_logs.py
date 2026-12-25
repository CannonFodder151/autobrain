"""add electricity charge logs (AUT-2075)"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import context, op

revision: str = "e1ectr1c1ty0"
down_revision: Union[str, None] = "m3rge09"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def _online() -> bool:
    return not context.is_offline_mode()

def _has_table(name: str) -> bool:
    if not _online():
        return False
    import sqlalchemy as _sa
    insp = _sa.inspect(op.get_bind())
    return name in insp.get_table_names()

def upgrade() -> None:
    if not _has_table("electricity_logs"):
        op.create_table(
            "electricity_logs",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("vehicle_id", sa.String(36), sa.ForeignKey("vehicles.id"), nullable=False),
            sa.Column("charge_date", sa.Date(), nullable=False),
            sa.Column("odometer_km", sa.Integer(), nullable=False),
            sa.Column("kwh", sa.Float(), nullable=False),
            sa.Column("price_per_kwh", sa.Float(), nullable=False),
            sa.Column("total_cost", sa.Float(), nullable=False),
            sa.Column("is_full_charge", sa.Boolean(), server_default=sa.text("true"), nullable=False),
            sa.Column("notes", sa.String(500)),
            sa.Column("km_per_kwh", sa.Float()),
            sa.Column("cost_per_km", sa.Float()),
            sa.Column("receipt_id", sa.String(36), sa.ForeignKey("receipts.id")),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_electricity_logs_vehicle_id", "electricity_logs", ["vehicle_id"])

def downgrade() -> None:
    if _has_table("electricity_logs"):
        op.drop_table("electricity_logs")
