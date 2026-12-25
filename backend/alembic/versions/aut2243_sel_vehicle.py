"""Add selected_vehicle_id to users for multi-vehicle garage context (AUT-2243).

Revision ID: aut2243_sel_vehicle
Revises: aut402_repair_hints
Create Date: 2026-12-25 00:00:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "aut2243_sel_vehicle"
down_revision: Union[str, None] = "aut402_repair_hints"
branch_labels: Union[Sequence[str], None] = None
depends_on: Union[Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "selected_vehicle_id",
            sa.String(36),
            sa.ForeignKey("vehicles.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "selected_vehicle_id")
