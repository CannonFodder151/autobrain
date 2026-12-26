"""household sharing tables

AUT-2290: multi-vehicle garage — household sharing.

households            an owner's named garage group
household_members     accepted members (viewer role, read-only dashboard)
household_vehicles    link table: vehicles grouped into a household
household_invites     pending/accepted/denied invites by email

DDL guarded so pre-existing tables (created by create_all fallback) apply as
no-ops (AUT-510 pattern).
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import context, op

revision: str = "h1o2u3s4e5h6o7l8d9"
down_revision: Union[str, Sequence[str], None] = ("m3rge09", "aut2243_sel_vehicle")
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
            sa.Column("owner_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("name", sa.String(120), nullable=False),
            sa.Column("vehicle_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("member_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                onupdate=sa.func.now(),
                nullable=False,
            ),
        )
        op.create_index("ix_households_owner_user_id", "households", ["owner_user_id"])
    if not _has_table("household_members"):
        op.create_table(
            "household_members",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("household_id", sa.String(36), sa.ForeignKey("households.id"), nullable=False),
            sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("role", sa.String(20), nullable=False, server_default="viewer"),
            sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
            sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
        )
        op.create_index("ix_household_members_household_id", "household_members", ["household_id"])
        op.create_index("ix_household_members_user_id", "household_members", ["user_id"])
    if not _has_table("household_vehicles"):
        op.create_table(
            "household_vehicles",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("household_id", sa.String(36), sa.ForeignKey("households.id"), nullable=False),
            sa.Column("vehicle_id", sa.String(36), sa.ForeignKey("vehicles.id"), nullable=False),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
        )
        op.create_index("ix_household_vehicles_household_id", "household_vehicles", ["household_id"])
        op.create_index("ix_household_vehicles_vehicle_id", "household_vehicles", ["vehicle_id"])
        op.create_unique_constraint(
            "uq_household_vehicle", "household_vehicles", ["household_id", "vehicle_id"]
        )
    if not _has_table("household_invites"):
        op.create_table(
            "household_invites",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("household_id", sa.String(36), sa.ForeignKey("households.id"), nullable=False),
            sa.Column("email", sa.String(255), nullable=False),
            sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("role", sa.String(20), nullable=False, server_default="viewer"),
            sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
            sa.Column("invited_by_user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
        )
        op.create_index("ix_household_invites_household_id", "household_invites", ["household_id"])
        op.create_index("ix_household_invites_invited_by_user_id", "household_invites", ["invited_by_user_id"])


def downgrade() -> None:
    if _has_table("household_invites"):
        op.drop_table("household_invites")
    if _has_table("household_vehicles"):
        op.drop_table("household_vehicles")
    if _has_table("household_members"):
        op.drop_table("household_members")
    if _has_table("households"):
        op.drop_table("households")
