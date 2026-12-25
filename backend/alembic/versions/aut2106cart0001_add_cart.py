"""add cart_items table

AUT-2106: per-user shopping cart for parts. Each cart row references a
vehicle and a product, so the mobile app can build an order from a cart.

Cart is user-scoped (one cart per user) but each line carries vehicle_id so
the API can validate vehicle access and route fulfillment to the right car.
"""

import sqlalchemy as sa
from alembic import op

revision: str = "aut2106cart0001"
down_revision: str | None = "m3rge09"

def _has_table(name: str) -> bool:
    from alembic import context
    if context.is_offline_mode():
        return False
    bind = op.get_bind()
    return name in sa.inspect(bind).get_table_names()


def upgrade() -> None:
    if _has_table("cart_items"):
        return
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
    op.drop_table("cart_items")
