"""OBD-II live sessions, samples and freeze/readiness/Mode 6 snapshots

Revision ID: aut1568obd
Revises: m3rge08
Create Date: 2026-12-20 10:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "aut1568obd"
down_revision: Union[str, Sequence[str], None] = "m3rge08"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "obd_sessions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("vehicle_id", sa.String(36), sa.ForeignKey("vehicles.id"), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="active"),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_obd_sessions_vehicle_id", "obd_sessions", ["vehicle_id"])

    op.create_table(
        "obd_samples",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "session_id",
            sa.String(36),
            sa.ForeignKey("obd_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("captured_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("rpm", sa.Float(), nullable=True),
        sa.Column("speed", sa.Float(), nullable=True),
        sa.Column("coolant", sa.Float(), nullable=True),
        sa.Column("load", sa.Float(), nullable=True),
        sa.Column("maf", sa.Float(), nullable=True),
        sa.Column("throttle", sa.Float(), nullable=True),
        sa.Column("iat", sa.Float(), nullable=True),
        sa.Column("lat", sa.Float(), nullable=True),
        sa.Column("lng", sa.Float(), nullable=True),
    )
    op.create_index("ix_obd_samples_session_id", "obd_samples", ["session_id"])
    op.create_index("ix_obd_samples_captured_at", "obd_samples", ["captured_at"])
    op.create_index("ix_obd_samples_session_captured", "obd_samples", ["session_id", "captured_at"])

    op.create_table(
        "obd_snapshots",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("vehicle_id", sa.String(36), sa.ForeignKey("vehicles.id"), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_obd_snapshots_vehicle_id", "obd_snapshots", ["vehicle_id"])
    op.create_index("ix_obd_snapshots_kind", "obd_snapshots", ["kind"])


def downgrade() -> None:
    op.drop_index("ix_obd_snapshots_kind", table_name="obd_snapshots")
    op.drop_index("ix_obd_snapshots_vehicle_id", table_name="obd_snapshots")
    op.drop_table("obd_snapshots")

    op.drop_index("ix_obd_samples_session_captured", table_name="obd_samples")
    op.drop_index("ix_obd_samples_captured_at", table_name="obd_samples")
    op.drop_index("ix_obd_samples_session_id", table_name="obd_samples")
    op.drop_table("obd_samples")

    op.drop_index("ix_obd_sessions_vehicle_id", table_name="obd_sessions")
    op.drop_table("obd_sessions")
