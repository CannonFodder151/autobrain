"""Add maintenance_schedules table for per-vehicle maintenance scheduling (AUT-2387).

Revision ID: aut2387_maint_sched
Revises: m3rge10
Create Date: 2026-12-26
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import context, op

revision: str = "aut2387_maint_sched"
down_revision: Union[str, Sequence[str], None] = "m3rge10"
branch_labels: Union[Sequence[str], None] = None
depends_on: Union[Sequence[str], None] = None

_MARKER = "created-by-aut2387_maint_sched"


def _has_table(name: str) -> bool:
    if context.is_offline_mode():
        return False
    return name in sa.inspect(op.get_bind()).get_table_names()


def upgrade() -> None:
    if _has_table("maintenance_schedules"):
        return
    op.create_table(
        "maintenance_schedules",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "vehicle_id",
            sa.String(36),
            sa.ForeignKey("vehicles.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("service_type", sa.String(60), nullable=True),
        sa.Column("interval_km", sa.Integer(), nullable=True),
        sa.Column("interval_days", sa.Integer(), nullable=True),
        sa.Column("next_due_date", sa.Date(), nullable=True, index=True),
        sa.Column("next_due_km", sa.Integer(), nullable=True),
        sa.Column("last_completed_date", sa.Date(), nullable=True),
        sa.Column("last_completed_km", sa.Integer(), nullable=True),
        sa.Column(
            "status",
            sa.String(20),
            nullable=False,
            server_default="active",
            index=True,
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_maintenance_schedules_vehicle_id", "maintenance_schedules", ["vehicle_id"]
    )


def downgrade() -> None:
    if not _has_table("maintenance_schedules"):
        return
    op.drop_table("maintenance_schedules")
