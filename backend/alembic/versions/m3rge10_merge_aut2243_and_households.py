"""Merge vehicle-selection (AUT-2243) and households (h1o2u3s4e5h6o7l8d9) heads (AUT-2361)."""
from typing import Sequence, Union

revision: str = "m3rge10"
down_revision: Union[str, Sequence[str], None] = ("aut2243_sel_vehicle", "h1o2u3s4e5h6o7l8d9")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
