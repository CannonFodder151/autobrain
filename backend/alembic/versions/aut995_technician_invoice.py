"""Add technician assignment to service records (AUT-995 workshop management)

Links a scheduled/completed service appointment to a technician (Engineer)
so the workshop can record who performed the work.

Revision ID: aut995_technician_invoice
Revises: aut1654_product_events
Create Date: 2026-12-20
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "aut995_technician_invoice"
down_revision: Union[str, Sequence[str], None] = "aut1654_product_events"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("service_records") as batch_op:
        batch_op.add_column(
            sa.Column("technician_id", sa.String(36), nullable=True, index=True)
        )
        batch_op.add_column(
            sa.Column("technician_name", sa.String(120), nullable=True)
        )
    op.create_foreign_key(
        "fk_service_records_technician_id_engineers",
        "service_records",
        "engineers",
        ["technician_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_service_records_technician_id_engineers",
        "service_records",
        type_="foreignkey",
    )
    with op.batch_alter_table("service_records") as batch_op:
        batch_op.drop_column("technician_name")
        batch_op.drop_column("technician_id")
