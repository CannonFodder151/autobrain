"""Add shop inventory tracking tables (AUT-2404).

Creates shop_inventory_items and shop_inventory_movements for the AutoBrain
Shop backend. Idempotent / guarded so a DB already at target (e.g. a
create_all bootstrap) is a no-op.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import context, op

revision: str = "aut2404_shop_inventory"
down_revision: Union[str, Sequence[str], None] = ("aut1851_db_indexes", "h1o2u3s4e5h6o7l8d9")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _table_exists(name: str) -> bool:
    if context.is_offline_mode():
        return False
    insp = sa.inspect(op.get_bind())
    return name in insp.get_table_names()


def upgrade() -> None:
    if not _table_exists("shop_inventory_items"):
        op.create_table(
            "shop_inventory_items",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("sku", sa.String(length=120), nullable=True),
            sa.Column("name", sa.String(length=255), nullable=False),
            sa.Column("category", sa.String(length=60), nullable=False, server_default="other"),
            sa.Column("quantity", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("reorder_point", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("unit_cost", sa.Float(), nullable=False, server_default="0"),
            sa.Column("unit_price", sa.Float(), nullable=False, server_default="0"),
            sa.Column("supplier", sa.String(length=255), nullable=True),
            sa.Column("location", sa.String(length=120), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("sku", name="uq_shop_inventory_items_sku"),
        )
        op.create_index("ix_shop_inventory_items_name", "shop_inventory_items", ["name"])
        op.create_index("ix_shop_inventory_items_category", "shop_inventory_items", ["category"])
        op.create_index("ix_shop_inventory_items_sku", "shop_inventory_items", ["sku"])

    if not _table_exists("shop_inventory_movements"):
        op.create_table(
            "shop_inventory_movements",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("item_id", sa.String(length=36), nullable=False),
            sa.Column("delta", sa.Integer(), nullable=False),
            sa.Column("reason", sa.String(length=60), nullable=False),
            sa.Column("reference", sa.String(length=120), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.ForeignKeyConstraint(
                ["item_id"], ["shop_inventory_items.id"], ondelete="CASCADE"
            ),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            "ix_shop_inventory_movements_item_id", "shop_inventory_movements", ["item_id"]
        )


def downgrade() -> None:
    if _table_exists("shop_inventory_movements"):
        try:
            op.drop_index("ix_shop_inventory_movements_item_id", table_name="shop_inventory_movements")
        except Exception:
            pass
        op.drop_table("shop_inventory_movements")
    if _table_exists("shop_inventory_items"):
        for name in ("ix_shop_inventory_items_sku", "ix_shop_inventory_items_category", "ix_shop_inventory_items_name"):
            try:
                op.drop_index(name, table_name="shop_inventory_items")
            except Exception:
                pass
        op.drop_table("shop_inventory_items")
