"""OBD coverage telemetry events (AUT-401 Phase 0)

Revision ID: aut1651cov
Revises: aut1654_product_events
Create Date: 2026-12-20 14:30:00.000000

"""
from typing import Sequence, Union

from alembic import context, op
import sqlalchemy as sa

revision: str = "aut1651cov"
down_revision: Union[str, Sequence[str], None] = "aut1654_product_events"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    if context.is_offline_mode():
        return False
    return name in sa.inspect(op.get_bind()).get_table_names()


def upgrade() -> None:
    if not _has_table("obd_coverage_events"):
        op.create_table(
            "obd_coverage_events",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("event", sa.String(40), nullable=False),
            sa.Column("tier", sa.String(16), nullable=True),
            sa.Column("reason_code", sa.String(40), nullable=True),
            sa.Column("description_source", sa.String(32), nullable=True),
            sa.Column("coverage_version", sa.String(16), nullable=True),
            sa.Column("vehicle_make", sa.String(80), nullable=True),
            sa.Column("vehicle_model", sa.String(80), nullable=True),
            sa.Column("vehicle_year", sa.Integer(), nullable=True),
            sa.Column("vehicle_hash", sa.String(64), nullable=True),
            sa.Column("session_id", sa.String(36), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_obd_coverage_events_event", "obd_coverage_events", ["event"])
        op.create_index("ix_obd_coverage_events_created_at", "obd_coverage_events", ["created_at"])


def downgrade() -> None:
    if _has_table("obd_coverage_events"):
        op.drop_index("ix_obd_coverage_events_created_at", table_name="obd_coverage_events")
        op.drop_index("ix_obd_coverage_events_event", table_name="obd_coverage_events")
        op.drop_table("obd_coverage_events")
