"""add history_packs table (AUT-1666: shareable history packs)

Revision ID: aut1666_history_packs
Revises: aut1654_product_events
Create Date: 2026-12-20 15:00:00.000000

"""
from typing import Sequence, Union

from alembic import context, op
import sqlalchemy as sa

revision: str = "aut1666_history_packs"
down_revision: Union[str, Sequence[str], None] = "aut1654_product_events"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def _has_table(name: str) -> bool:
    if context.is_offline_mode():
        return False
    return name in sa.inspect(op.get_bind()).get_table_names()

def upgrade() -> None:
    if _has_table("history_packs"):
        return
    op.create_table(
        "history_packs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("vehicle_id", sa.String(36), sa.ForeignKey("vehicles.id"), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("object_key", sa.String(255), nullable=False),
        sa.Column("format", sa.String(8), nullable=False, server_default="zip"),
        sa.Column("content_type", sa.String(64), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("record_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("schema_version", sa.String(32), nullable=False),
        sa.Column("included_fields", sa.Text(), nullable=True),
        sa.Column("consent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("consent_policy_version", sa.String(32), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("token_hash", name="uq_history_packs_token_hash"),
        sa.UniqueConstraint("object_key", name="uq_history_packs_object_key"),
    )
    op.create_index("ix_history_packs_vehicle_id", "history_packs", ["vehicle_id"])
    op.create_index("ix_history_packs_user_id", "history_packs", ["user_id"])
    op.create_index("ix_history_packs_expires_at", "history_packs", ["expires_at"])

def downgrade() -> None:
    if not _has_table("history_packs"):
        return
    op.drop_index("ix_history_packs_expires_at", table_name="history_packs")
    op.drop_index("ix_history_packs_user_id", table_name="history_packs")
    op.drop_index("ix_history_packs_vehicle_id", table_name="history_packs")
    op.drop_table("history_packs")
