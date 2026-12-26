"""Merge vehicle selection (AUT-2243) and household sharing (AUT-2290) heads into one (AUT-2370).

Both branches descend from aut402_repair_hints, leaving two alembic heads and
breaking ``alembic upgrade head`` at hosted bootstrap (falls back to
``create_all``, silently never applying migration-only DDL). This merge
re-unifies them so the AUT-702 single-head guard passes.
No schema change.
"""
from typing import Sequence, Union

from alembic import op

revision: str = "m3rge10"
down_revision: Union[str, Sequence[str], None] = (
    "h1o2u3s4e5h6o7l8d9",
    "aut2243_sel_vehicle",
)
branch_labels: Union[Sequence[str], None] = None
depends_on: Union[Sequence[str], None] = None

def upgrade() -> None:
    pass

def downgrade() -> None:
    pass
