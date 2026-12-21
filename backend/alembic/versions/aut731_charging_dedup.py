"""Enforce charging-station (source, source_id) uniqueness + widen notify kind (AUT-731).

Revision ID: aut731_charging_dedup
Revises: aut412_charging_watchlist
Create Date: 2026-12-20 00:00:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import context, op

# revision identifiers, used by Alembic.
revision: str = "aut731_charging_dedup"
down_revision: Union[str, None] = "aut412_charging_watchlist"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _online() -> bool:
    return not context.is_offline_mode()


def _has_table(name: str) -> bool:
    if not _online():
        return False
    return name in sa.inspect(op.get_bind()).get_table_names()


def _has_unique_constraint(table: str, name: str) -> bool:
    if not _online():
        return False
    return any(uc.get("name") == name for uc in sa.inspect(op.get_bind()).get_unique_constraints(table))


def _column_type(table: str, column: str):
    if not _online():
        return None
    for col in sa.inspect(op.get_bind()).get_columns(table):
        if col["name"] == column:
            return col["type"]
    return None


def upgrade() -> None:
    if not _has_table("charging_stations"):
        return

    # Merge duplicate stations per (source, source_id), keeping the oldest, then
    # constrain the pair so overlapping ingests can no longer create duplicates.
    if not _has_unique_constraint("charging_stations", "uq_charging_station_source"):
        conn = op.get_bind()
        dupes = conn.execute(
            sa.text(
                "SELECT source, source_id FROM charging_stations "
                "GROUP BY source, source_id HAVING count(*) > 1"
            )
        ).all()
        for source, source_id in dupes:
            rows = conn.execute(
                sa.text(
                    "SELECT id FROM charging_stations WHERE source = :s AND source_id = :sid "
                    "ORDER BY created_at ASC NULLS FIRST, id ASC"
                ),
                {"s": source, "sid": source_id},
            ).scalars().all()
            keep, drops = rows[0], rows[1:]
            for drop in drops:
                conn.execute(
                    sa.text("UPDATE charging_prices SET station_id = :keep WHERE station_id = :drop"),
                    {"keep": keep, "drop": drop},
                )
                conn.execute(
                    sa.text("UPDATE charging_price_watchlist SET station_id = :keep WHERE station_id = :drop"),
                    {"keep": keep, "drop": drop},
                )
                conn.execute(
                    sa.text("DELETE FROM charging_stations WHERE id = :drop"),
                    {"drop": drop},
                )
        op.create_unique_constraint(
            "uq_charging_station_source", "charging_stations", ["source", "source_id"]
        )

    # Widen notification_deliveries.kind so long charging-alert keys (UUID station
    # + connector + day) fit the persisted column instead of overflowing on insert.
    if _has_table("notification_deliveries"):
        cur = _column_type("notification_deliveries", "kind")
        if isinstance(cur, sa.String) and cur.length is not None and cur.length < 255:
            op.alter_column(
                "notification_deliveries",
                "kind",
                existing_type=sa.String(30),
                type_=sa.String(255),
                existing_nullable=False,
            )


def downgrade() -> None:
    if _has_table("notification_deliveries"):
        cur = _column_type("notification_deliveries", "kind")
        if isinstance(cur, sa.String) and cur.length == 255:
            op.alter_column(
                "notification_deliveries",
                "kind",
                existing_type=sa.String(255),
                type_=sa.String(30),
                existing_nullable=False,
            )
    if _has_table("charging_stations") and _has_unique_constraint(
        "charging_stations", "uq_charging_station_source"
    ):
        op.drop_constraint("uq_charging_station_source", "charging_stations", type_="unique")
