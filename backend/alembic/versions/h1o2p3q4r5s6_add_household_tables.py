"""household multi-vehicle tables (AUT-404)

Additive: households, household_members, household_vehicles. No backfill.
Rollback drops the three tables.
Idempotent: upgrade() is a no-op for any table that already exists, because
hosted bootstrap seeds the schema via create_all (which creates these tables
ahead of the Alembic chain) and then runs `alembic upgrade head`.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import context, op

revision: str = "h1o2p3q4r5s6"
down_revision: Union[str, Sequence[str], None] = "aut1666_history_packs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _existing_tables() -> set[str]:
    if context.is_offline_mode():
        return set()
    return set(sa.inspect(op.get_bind()).get_table_names())


def _create_if_missing(table_name: str, *parts) -> None:
    if table_name not in _existing_tables():
        op.create_table(table_name, *parts)


def upgrade() -> None:
    _create_if_missing(
        "households",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column(
            "owner_user_id",
            sa.String(length=36),
            sa.ForeignKey("users.id"),
            nullable=False,
            index=True,
        ),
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
        sa.PrimaryKeyConstraint("id"),
    )

    _create_if_missing(
        "household_members",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column(
            "household_id",
            sa.String(length=36),
            sa.ForeignKey("households.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "user_id",
            sa.String(length=36),
            sa.ForeignKey("users.id"),
            nullable=False,
            index=True,
        ),
        sa.Column("role", sa.String(length=16), nullable=False, server_default="viewer"),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "household_id", "user_id", name="uq_household_member"
        ),
    )

    _create_if_missing(
        "household_vehicles",
        sa.Column(
            "household_id",
            sa.String(length=36),
            sa.ForeignKey("households.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "vehicle_id",
            sa.String(length=36),
            sa.ForeignKey("vehicles.id"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "added_by_user_id",
            sa.String(length=36),
            sa.ForeignKey("users.id"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("household_id", "vehicle_id"),
        sa.UniqueConstraint("vehicle_id", name="uq_household_vehicle"),
        sa.UniqueConstraint(
            "household_id", "vehicle_id", name="uq_household_vehicle_link"
        ),
    )


def _drop_if_exists(table_name: str) -> None:
    if table_name in _existing_tables():
        op.drop_table(table_name)


def downgrade() -> None:
    _drop_if_exists("household_vehicles")
    _drop_if_exists("household_members")
    _drop_if_exists("households")
