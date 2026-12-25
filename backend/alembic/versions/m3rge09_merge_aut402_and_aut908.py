"""Merge repair_hints (AUT-402) and db indexes (AUT-908) heads into one (AUT-2089)."""
from typing import Sequence, Union

from alembic import op

revision: str = "m3rge09"
down_revision: Union[str, Sequence[str], None] = ("aut402_repair_hints", "aut908_db_indexes")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    pass

def downgrade() -> None:
    pass
