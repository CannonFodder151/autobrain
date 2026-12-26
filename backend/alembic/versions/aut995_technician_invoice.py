"""Add technician assignment to service records (AUT-995 workshop management)

Links a scheduled/completed service appointment to a technician (Engineer)
so the workshop can record who performed the work.

Idempotent: when the columns (and their foreign key) already exist — e.g. on
a ``create_all``-built database from the ``app.db.bootstrap`` fallback, where
the ``ServiceRecord`` model already declares ``technician_id``/``technician_name``
— ``upgrade()`` skips the DDL instead of raising ``DuplicateColumnError``.

Revision ID: aut995_technician_invoice
Revises: aut1654_product_events
Create Date: 2026-12-20

AUT-5088: the branch model declares technician_id/technician_name, so a
create_all-built DB already has them; a plain ADD COLUMN turned every
alembic upgrade against such a DB into DuplicateColumnError.
"""

from typing import Any, Sequence, Union

import sqlalchemy as sa
from alembic import context, op

revision: str = "aut995_technician_invoice"
down_revision: Union[str, Sequence[str], None] = "aut1654_product_events"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_FK = "fk_service_records_technician_id_engineers"


def _columns(table: str) -> list[dict[str, Any]]:
    if context.is_offline_mode():
        return []
    insp = sa.inspect(op.get_bind())
    if table not in insp.get_table_names():
        return []
    return insp.get_columns(table)


def _foreign_keys(table: str) -> list[dict[str, Any]]:
    if context.is_offline_mode():
        return []
    insp = sa.inspect(op.get_bind())
    if table not in insp.get_table_names():
        return []
    return insp.get_foreign_keys(table)


def upgrade() -> None:
    existing = {c["name"] for c in _columns("service_records")}
    with op.batch_alter_table("service_records") as batch_op:
        if "technician_id" not in existing:
            batch_op.add_column(
                sa.Column("technician_id", sa.String(36), nullable=True, index=True)
            )
        if "technician_name" not in existing:
            batch_op.add_column(
                sa.Column("technician_name", sa.String(120), nullable=True)
            )
    # Only add the FK when this revision introduced the column: a
    # create_all-built DB already carries the column (and its own FK), so
    # adding it again would duplicate the constraint.
    if "technician_id" not in existing:
        op.create_foreign_key(
            _FK,
            "service_records",
            "engineers",
            ["technician_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    op.drop_constraint(_FK, "service_records", type_="foreignkey")
    with op.batch_alter_table("service_records") as batch_op:
        batch_op.drop_column("technician_name")
        batch_op.drop_column("technician_id")
