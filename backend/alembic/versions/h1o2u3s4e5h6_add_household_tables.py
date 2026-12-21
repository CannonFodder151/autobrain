"""add_household_tables

AUT-404 household multi-vehicle management: households, household_members,
household_vehicles. Additive, reversible migration; no backfill. Rollback drops
the 3 tables. Guarded so the table-exists create_all fallback path applies
cleanly as a no-op (the repo's alembic graph is branched; dev/tests create
tables via Base.metadata.create_all instead of ``alembic upgrade head``).
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import context, op

revision: str = "h1o2u3s4e5h6"
down_revision: Union[str, None] = "aut1658_reminder_cycle"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _online() -> bool:
    return not context.is_offline_mode()


def _has_table(name: str) -> bool:
    if not _online():
        return False
    insp = sa.inspect(op.get_bind())
    return name in insp.get_table_names()


def upgrade() -> None:
    if not _has_table("households"):
        op.create_table(
            "households",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("name", sa.String(120), nullable=False),
            sa.Column("owner_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now(), nullable=False),
        )
        op.create_index("ix_households_owner_user_id", "households", ["owner_user_id"])

    if not _has_table("household_members"):
        op.create_table(
            "household_members",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("household_id", sa.String(36), sa.ForeignKey("households.id", ondelete="CASCADE"), nullable=False),
            sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("role", sa.String(16), nullable=False, server_default="viewer"),
            sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
            sa.UniqueConstraint("household_id", "user_id", name="uq_household_member"),
        )
        op.create_index("ix_household_members_household_id", "household_members", ["household_id"])
        op.create_index("ix_household_members_user_id", "household_members", ["user_id"])

    if not _has_table("household_vehicles"):
        op.create_table(
            "household_vehicles",
            sa.Column("household_id", sa.String(36), sa.ForeignKey("households.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("vehicle_id", sa.String(36), sa.ForeignKey("vehicles.id"), primary_key=True),
            sa.Column("added_by_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("vehicle_id", name="uq_household_vehicle"),
        )
        op.create_index("ix_household_vehicles_vehicle_id", "household_vehicles", ["vehicle_id"])


def downgrade() -> None:
    if _has_table("household_vehicles"):
        op.drop_table("household_vehicles")
    if _has_table("household_members"):
        op.drop_table("household_members")
    if _has_table("households"):
        op.drop_table("households")
