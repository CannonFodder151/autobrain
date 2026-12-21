"""Add persisted steps_done to service_records.

AUT-400 Phase 2: service_records gains a nullable `steps_done` column storing
a JSON list of done step indices (mirrors the existing `steps` JSON text
column). Nullable so existing records keep working: old records read back as
an empty steps_done list via the API schema.

Guarded column add so databases bootstrapped via create_all apply cleanly.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import context, op

revision: str = "n9m8l7k6j5h4"
down_revision: Union[str, Sequence[str], None] = "aut1658_reminder_cycle"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def _columns(table: str) -> set[str]:
    bind = op.get_bind()
    return {c["name"] for c in sa.inspect(bind).get_columns(table)}

def upgrade() -> None:
    if "steps_done" not in _columns("service_records"):
        op.add_column(
            "service_records",
            sa.Column("steps_done", sa.Text(), nullable=True),
        )

def downgrade() -> None:
    if "steps_done" in _columns("service_records"):
        op.drop_column("service_records", "steps_done")
