"""merge_heads_and_add_vehicle_location_privacy

Revision ID: m3rge10_add_vehicle_location_privacy
Revises: g7h8i9j0k1l3, h1i2j3k4l5m7, f7e8d9c0b1a2
Create Date: 2026-12-26 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "m3rge10_add_vehicle_location_privacy"
down_revision: Union[str, Sequence[str], None] = ("g7h8i9j0k1l3", "h1i2j3k4l5m7", "f7e8d9c0b1a2")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("vehicles", sa.Column("location_privacy", sa.String(length=16), nullable=False, server_default="exact"))


def downgrade() -> None:
    op.drop_column("vehicles", "location_privacy")
