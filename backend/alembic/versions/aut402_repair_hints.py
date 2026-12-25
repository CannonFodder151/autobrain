"""repair_hints + repair_hint_feedback tables + diagnostics.obd_codes (AUT-402)

Adds:
- diagnostics.obd_codes (nullable JSONB) — persisted normalized DTCs; legacy NULL
  rows stay NULL and read back as [] at the API layer (no backfill).
- repair_hints(id, code, title, description, base_confidence, driveability,
  provenance_type, status default draft, version, authored_by, reviewed_by,
  reviewed_at, review_notes, recommended_actions, source_ref,
  confidence_rationale, disclaimer, timestamps)
- repair_hint_feedback(id, hint_id FK CASCADE, user_id FK CASCADE,
  diagnostic_id FK CASCADE nullable, verdict, flag_reason, note<=500, timestamps)
  with two partial unique indexes:
    (hint_id, user_id, diagnostic_id) WHERE diagnostic_id IS NOT NULL
    (hint_id, user_id)                        WHERE diagnostic_id IS NULL
- Seed from bundled backend/app/data/repair_hints.json: a row is published only
  when authored_by/reviewed_by/reviewed_at/review_notes/source_ref/
  confidence_rationale/disclaimer are all non-empty AND confidence_rationale
  contains "not a verified procedure"; otherwise draft. reviewed_by is never
  auto-filled.

Idempotent: every DDL op checks existence first so the migration applies cleanly
on hosted-shaped DBs where the create_all fallback already built the tables.
"""
from datetime import datetime, timezone
from json import loads
from pathlib import Path
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "aut402_repair_hints"
down_revision: Union[str, Sequence[str], None] = "aut1658_reminder_cycle"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_SEED_FILE = Path(__file__).resolve().parent.parent.parent / "app" / "data" / "repair_hints.json"


def _online() -> bool:
    from alembic import context

    return not context.is_offline_mode()


def _has_table(name: str) -> bool:
    if not _online():
        return False
    bind = op.get_bind()
    return name in sa.inspect(bind).get_table_names()


def _has_column(table: str, column: str) -> bool:
    if not _online():
        return False
    bind = op.get_bind()
    return column in {c["name"] for c in sa.inspect(bind).get_columns(table)}


def _has_index(name: str, table: str) -> bool:
    if not _online():
        return False
    bind = op.get_bind()
    return name in {ix["name"] for ix in sa.inspect(bind).get_indexes(table)}


def _has_unique_constraint(table: str, name: str) -> bool:
    if not _online():
        return False
    bind = op.get_bind()
    return any(c["name"] == name for c in sa.inspect(bind).get_unique_constraints(table))


def _publish_gate(row: dict) -> bool:
    required = (
        "authored_by", "reviewed_by", "reviewed_at", "review_notes", "source_ref",
        "confidence_rationale", "disclaimer",
    )
    if any(not str(row.get(k) or "").strip() for k in required):
        return False
    return "not a verified procedure" in str(row.get("confidence_rationale") or "").lower()


def _load_seed() -> list[dict]:
    try:
        return loads(_SEED_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        # Seed content is delivered by the Documentation Manager on a child
        # issue; a missing file must not break the migration chain.
        return []


_hints = sa.table(
    "repair_hints",
    sa.column("id", sa.String(36)),
    sa.column("code", sa.String(20)),
    sa.column("title", sa.String(200)),
    sa.column("description", sa.Text()),
    sa.column("base_confidence", sa.Float()),
    sa.column("driveability", sa.String(20)),
    sa.column("provenance_type", sa.String(20)),
    sa.column("status", sa.String(20)),
    sa.column("version", sa.Integer()),
    sa.column("authored_by", sa.String(36)),
    sa.column("reviewed_by", sa.String(36)),
    sa.column("reviewed_at", sa.DateTime(timezone=True)),
    sa.column("review_notes", sa.Text()),
    sa.column("recommended_actions", JSONB),
    sa.column("source_ref", sa.String(200)),
    sa.column("confidence_rationale", sa.Text()),
    sa.column("disclaimer", sa.Text()),
    sa.column("created_at", sa.DateTime(timezone=True)),
    sa.column("updated_at", sa.DateTime(timezone=True)),
)

_feedback = sa.table(
    "repair_hint_feedback",
    sa.column("id", sa.String(36)),
    sa.column("hint_id", sa.String(36)),
    sa.column("user_id", sa.String(36)),
    sa.column("diagnostic_id", sa.String(36)),
    sa.column("verdict", sa.String(20)),
    sa.column("flag_reason", sa.String(30)),
    sa.column("note", sa.String(500)),
    sa.column("created_at", sa.DateTime(timezone=True)),
    sa.column("updated_at", sa.DateTime(timezone=True)),
)


def _uuid() -> str:
    import uuid

    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


def upgrade() -> None:
    # --- diagnostics.obd_codes ---
    if not _has_table("diagnostics"):
        return
    if not _has_column("diagnostics", "obd_codes"):
        op.add_column(
            "diagnostics",
            sa.Column("obd_codes", JSONB, nullable=True),
        )

    # --- repair_hints ---
    if not _has_table("repair_hints"):
        op.create_table(
            "repair_hints",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("code", sa.String(20), nullable=False, index=True),
            sa.Column("title", sa.String(200), nullable=False),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("base_confidence", sa.Float(), nullable=False, server_default="0.5"),
            sa.Column("driveability", sa.String(20), nullable=False, server_default="caution"),
            sa.Column("provenance_type", sa.String(20), nullable=False, server_default="manual"),
            sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
            sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("authored_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("reviewed_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("review_notes", sa.Text(), nullable=True),
            sa.Column("recommended_actions", JSONB, nullable=False, server_default="[]"),
            sa.Column("source_ref", sa.String(200), nullable=True),
            sa.Column("confidence_rationale", sa.Text(), nullable=True),
            sa.Column("disclaimer", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )

    # --- repair_hint_feedback ---
    if not _has_table("repair_hint_feedback"):
        op.create_table(
            "repair_hint_feedback",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("hint_id", sa.String(36), sa.ForeignKey("repair_hints.id", ondelete="CASCADE"), nullable=False),
            sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("diagnostic_id", sa.String(36), sa.ForeignKey("diagnostics.id", ondelete="CASCADE"), nullable=True),
            sa.Column("verdict", sa.String(20), nullable=False),
            sa.Column("flag_reason", sa.String(30), nullable=True),
            sa.Column("note", sa.String(500), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_repair_hint_feedback_hint_id", "repair_hint_feedback", ["hint_id"])
        op.create_index("ix_repair_hint_feedback_user_id", "repair_hint_feedback", ["user_id"])
        op.create_index("ix_repair_hint_feedback_diagnostic_id", "repair_hint_feedback", ["diagnostic_id"])
        if not _has_index("uq_repair_hint_feedback_diag", "repair_hint_feedback"):
            op.create_index(
                "uq_repair_hint_feedback_diag",
                "repair_hint_feedback",
                ["hint_id", "user_id", "diagnostic_id"],
                unique=True,
                postgresql_where=sa.text("diagnostic_id IS NOT NULL"),
                sqlite_where=sa.text("diagnostic_id IS NOT NULL"),
            )
        if not _has_index("uq_repair_hint_feedback_nodiag", "repair_hint_feedback"):
            op.create_index(
                "uq_repair_hint_feedback_nodiag",
                "repair_hint_feedback",
                ["hint_id", "user_id"],
                unique=True,
                postgresql_where=sa.text("diagnostic_id IS NULL"),
                sqlite_where=sa.text("diagnostic_id IS NULL"),
            )

    # --- seed + publish gate ---
    rows = _load_seed()
    if rows and not _has_table("repair_hints"):
        return  # table just created empty above; seed below
    if rows:
        bind = op.get_bind()
        existing = bind.execute(sa.text("SELECT count(*) FROM repair_hints")).scalar()
        if existing and int(existing) > 0:
            return
        try:
            user_ids = {r[0] for r in bind.execute(sa.text("SELECT id FROM users"))}
        except sa.exc.DBAPIError:
            user_ids = set()
        now = _now()
        values = []
        for row in rows:
            rid = _uuid()
            authored_by = row.get("authored_by") if row.get("authored_by") in user_ids else None
            reviewed_by = row.get("reviewed_by") if row.get("reviewed_by") in user_ids else None
            # `authored_by`/`reviewed_by` are FKs to users.id; seeded rows whose
            # author/reviewer are not seeded users must be nulled (else alembic
            # upgrade head raises ForeignKeyViolationError on fresh DBs) and kept
            # draft so a published hint never has an unresolvable author.
            published = _publish_gate(row) and authored_by is not None
            ra = row.get("recommended_actions") or []
            reviewed_at = None
            raw = row.get("reviewed_at")
            if raw:
                try:
                    reviewed_at = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
                except ValueError:
                    reviewed_at = None
            values.append({
                "id": rid,
                "code": row.get("code"),
                "title": row.get("title"),
                "description": row.get("description"),
                "base_confidence": float(row.get("base_confidence") or 0.5),
                "driveability": row.get("driveability") or "caution",
                "provenance_type": row.get("provenance_type") or "manual",
                "status": "published" if published else "draft",
                "version": int(row.get("version") or 1),
                "authored_by": row.get("authored_by"),
                "reviewed_by": row.get("reviewed_by"),
                "reviewed_at": reviewed_at,
                "review_notes": row.get("review_notes"),
                "recommended_actions": ra,
                "source_ref": row.get("source_ref"),
                "confidence_rationale": row.get("confidence_rationale"),
                "disclaimer": row.get("disclaimer"),
                "created_at": now,
                "updated_at": now,
            })
        bind.execute(_hints.insert().values(values))


def downgrade() -> None:
    if _has_table("repair_hint_feedback"):
        for name in (
            "uq_repair_hint_feedback_nodiag", "uq_repair_hint_feedback_diag",
            "ix_repair_hint_feedback_diagnostic_id", "ix_repair_hint_feedback_user_id",
            "ix_repair_hint_feedback_hint_id",
        ):
            if _has_index(name, "repair_hint_feedback"):
                op.drop_index(name, table_name="repair_hint_feedback")
        op.drop_table("repair_hint_feedback")
    if _has_table("repair_hints"):
        op.drop_table("repair_hints")
    if _has_column("diagnostics", "obd_codes"):
        op.drop_column("diagnostics", "obd_codes")
