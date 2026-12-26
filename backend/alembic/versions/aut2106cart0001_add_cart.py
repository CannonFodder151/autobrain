"""add cart_items table

AUT-2106: per-user shopping cart for parts. Each cart row references a
vehicle and a product, so the mobile app can build an order from a cart.

Cart is user-scoped (one cart per user) but each line carries vehicle_id so
the API can validate vehicle access and route fulfillment to the right car.
"""

import sqlalchemy as sa
from alembic import context, op

revision: str = "aut2106cart0001"
down_revision: str | None = "a1b7c3d4e5f7"

def _online() -> bool:
    return not context.is_offline_mode()

def _has(bind, table: str) -> bool:
    return sa.inspect(bind).has_table(table)

def upgrade() -> None:
    bind = op.get_bind()
    if _online() and not _has(bind, "cart_items"):
        op.create_table(
            "cart_items",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id"), nullable=False, index=True),
            sa.Column("vehicle_id", sa.String(length=36), sa.ForeignKey("vehicles.id"), nullable=False, index=True),
            sa.Column("product_id", sa.String(length=64), nullable=False),
            sa.Column("product_name", sa.String(length=255), nullable=False),
            sa.Column("price", sa.Float(), nullable=False, server_default="0.0"),
            sa.Column("quantity", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )

def downgrade() -> None:
    bind = op.get_bind()
    if _online() and _has(bind, "cart_items"):
        op.drop_table("cart_items")
