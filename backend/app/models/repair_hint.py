"""Repair Intelligence Layer tables (AUT-402 / §4.4)."""
import uuid
from datetime import datetime
from sqlalchemy import DateTime, ForeignKey, Index, Integer, JSON, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from app.db.session import Base

JSONBOrJSON = JSON().with_variant(JSONB, "postgresql")


def _uuid() -> str:
    return str(uuid.uuid4())


class RepairHint(Base):
    __tablename__ = "repair_hints"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    code: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    base_confidence: Mapped[float] = mapped_column(nullable=False, default=0.5)
    driveability: Mapped[str] = mapped_column(String(20), nullable=False, default="caution")
    provenance_type: Mapped[str] = mapped_column(String(20), nullable=False, default="manual")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    authored_by: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    recommended_actions: Mapped[list[str]] = mapped_column(JSONBOrJSON, nullable=False, default=list)
    source_ref: Mapped[str | None] = mapped_column(String(200), nullable=True)
    confidence_rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    disclaimer: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    __table_args__ = (
        Index("ix_repair_hints_provenance", "provenance_type"),
        Index("ix_repair_hints_status_code", "status", "code"),
    )


class RepairHintFeedback(Base):
    __tablename__ = "repair_hint_feedback"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    hint_id: Mapped[str] = mapped_column(String(36), ForeignKey("repair_hints.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    diagnostic_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("diagnostics.id", ondelete="CASCADE"), nullable=True, index=True)
    verdict: Mapped[str] = mapped_column(String(20), nullable=False)
    flag_reason: Mapped[str | None] = mapped_column(String(30), nullable=True)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    __table_args__ = (
        Index("uq_repair_hint_feedback_diag", "hint_id", "user_id", "diagnostic_id", unique=True, postgresql_where=text("diagnostic_id IS NOT NULL")),
        Index("uq_repair_hint_feedback_nodiag", "hint_id", "user_id", unique=True, postgresql_where=text("diagnostic_id IS NULL")),
    )
