"""Merge AUT-2106 cart head with m3rge09 (AUT-2128 CI fix).

The cart migration chain (aut2106cart0001) forked off the trunk, leaving a
second alembic head next to m3rge09, which broke ``alembic upgrade head`` and
the AUT-702 single-head guard on feat/aut-2106-cart-fitment-api. No schema
change.
"""
from typing import Sequence, Union

from alembic import op

revision: str = "m3rge10"
down_revision: Union[str, Sequence[str], None] = ("aut2106cart0001", "h1o2u3s4e5h6o7l8d9")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    pass

def downgrade() -> None:
    pass
