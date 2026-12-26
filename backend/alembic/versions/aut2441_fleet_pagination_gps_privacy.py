"""Fleet pagination + coarse GPS privacy (AUT-2441 / AUT-2439).

Adds ``users.gps_privacy_mode`` (exact|coarse). In coarse mode the fleet
endpoints round exposed lat/lon so exact location is not exposed to vehicle
owners. Fleet pagination itself is query-parameter driven (limit/offset) and
requires no schema change.

Parent: AUT-SD-002.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "aut2441_fleet_pagination_gps_privacy"
down_revision: Union[str, Sequence[str], None] = "m3rge08"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_GPS_PRIVACY_MODES = ("exact", "coarse")


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.add_column(
            sa.Column(
                "gps_privacy_mode",
                sa.String(length=8),
                nullable=False,
                server_default="exact",
            )
        )
    op.create_check_constraint(
        "ck_users_gps_privacy_mode",
        "users",
        sa.text("gps_privacy_mode IN ('exact', 'coarse')"),
    )


def downgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.drop_constraint("ck_users_gps_privacy_mode", type_="check")
        batch.drop_column("gps_privacy_mode")
