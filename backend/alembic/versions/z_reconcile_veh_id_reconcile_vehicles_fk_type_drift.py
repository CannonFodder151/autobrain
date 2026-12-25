"""Reconcile vehicles.id / vehicle FK type drift (AUT-2118).

Live/CI databases may have drifted so that vehicles.id (and the vehicle_id FK
columns) are uuid-typed while models/migrations declare varchar(36). This
breaks FK creation (DatatypeMismatchError). Convert drifted columns to
varchar(36) idempotently. No-op on already-correct schemas.

Revision ID: z_reconcile_veh_id
Revises: m3rge01
Create Date: 2026-12-25
"""
from typing import Sequence, Union

from alembic import op

revision: str = "z_reconcile_veh_id"
down_revision: Union[str, None] = "m3rge01"
branch_labels: Union[Sequence[str], None] = None
depends_on: Union[Sequence[str], None] = None

_TABLES = [
    "vehicles",
    "fuel_logs",
    "modifications",
    "parts",
    "receipts",
    "service_records",
    "valuation_snapshots",
    "vehicle_events",
    "diagnostics",
]


def upgrade() -> None:
    for table in _TABLES:
        col = "id" if table == "vehicles" else "vehicle_id"
        op.execute(
            f"""
            DO $$
            BEGIN
                IF EXISTS (
                    SELECT 1 FROM information_schema.columns
                    WHERE table_name = '{table}' AND column_name = '{col}'
                      AND data_type = 'uuid'
                ) THEN
                    ALTER TABLE {table} ALTER COLUMN {col} TYPE varchar(36) USING {col}::text;
                END IF;
            END $$;
            """
        )


def downgrade() -> None:
    pass
