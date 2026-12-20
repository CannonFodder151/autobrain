"""add product_events table (AUT-400 Phase 0 telemetry)

Minimal server-side event recorder for service-plan telemetry. Internal
vehicle id + service metadata only; no VIN/PII.

Revision ID: aut1654_product_events
Revises: aut1568obd
Create Date: 2026-12-20
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import context, op

revision: str = "aut1654_product_events"
down_revision: Union[str, Sequence[str], None] = "aut1568obd"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    if context.is_offline_mode():
        return False
    return name in sa.inspect(op.get_bind()).get_table_names()


def upgrade() -> None:
    if _has_table("product_events"):
        return
    op.create_table(
        "product_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("event_name", sa.String(64), nullable=False),
        sa.Column("vehicle_id", sa.String(36), nullable=True),
        sa.Column("service_type", sa.String(60), nullable=True),
        sa.Column("source", sa.String(20), nullable=True),
        sa.Column("priority", sa.String(20), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_product_events_event_name", "product_events", ["event_name"])
    op.create_index("ix_product_events_vehicle_id", "product_events", ["vehicle_id"])
    op.create_index("ix_product_events_created_at", "product_events", ["created_at"])


def downgrade() -> None:
    if not _has_table("product_events"):
        return
    op.drop_index("ix_product_events_created_at", table_name="product_events")
    op.drop_index("ix_product_events_vehicle_id", table_name="product_events")
    op.drop_index("ix_product_events_event_name", table_name="product_events")
    op.drop_table("product_events")
