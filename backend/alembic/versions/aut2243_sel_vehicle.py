"""Add selected_vehicle_id to users for multi-vehicle garage context (AUT-2243).

Revision ID: aut2243_sel_vehicle
Revises: aut402_repair_hints
Create Date: 2026-12-25 00:00:00.000000

AUT-2257: a create_all-built DB may already carry users.selected_vehicle_id.
upgrade() was already idempotent, but downgrade() dropped the column even when
this revision did not create it, destroying real data on hosted-shaped DBs.
Stamp the column with _MARKER when we create it; downgrade() only drops when
the marker proves ownership.
"""

from typing import Any, Sequence, Union

import sqlalchemy as sa
from alembic import context, op

revision: str = "aut2243_sel_vehicle"
down_revision: Union[str, None] = "aut402_repair_hints"
branch_labels: Union[Sequence[str], None] = None
depends_on: Union[Sequence[str], None] = None

_MARKER = "created-by-aut2243_sel_vehicle"

def _columns(table: str) -> list[dict[str, Any]]:
    if context.is_offline_mode():
        return []
    insp = sa.inspect(op.get_bind())
    if table not in insp.get_table_names():
        return []
    return insp.get_columns(table)

def upgrade() -> None:
    if "selected_vehicle_id" not in {c["name"] for c in _columns("users")}:
        op.add_column(
            "users",
            sa.Column(
                "selected_vehicle_id",
                sa.String(36),
                sa.ForeignKey("vehicles.id", ondelete="SET NULL"),
                nullable=True,
                comment=_MARKER,
            ),
        )

def downgrade() -> None:
    col = next((c for c in _columns("users") if c["name"] == "selected_vehicle_id"), None)
    if col is not None and col.get("comment") == _MARKER:
        op.drop_column("users", "selected_vehicle_id")
