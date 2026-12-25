"""AUT-402 backend tests: Repair Intelligence Layer (PRD §4.3/4.5).

Formula/retirement/schema/seed tests run offline (no DB). End-to-end CRUD lives
in CI against Postgres.
"""

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

import json

from app.schemas.repair_hint import (
    RepairHintFeedbackRequest,
    RepairHintOut,
    compute_adjusted_confidence,
    confidence_label,
    flag_rate,
    should_auto_retire,
)
from app.api.v1.repair_hints import _normalize_codes


def adj(base: float, prov: str, helpful: int, not_helpful: int, flags: int) -> Decimal:
    return compute_adjusted_confidence(base, prov, helpful, not_helpful, flags)


# --- formula boundaries (§4.3) ---

def test_label_boundaries_0449_0450():
    assert confidence_label(adj(0.449, "manual", 2, 0, 0)) == "Low"
    assert confidence_label(adj(0.450, "manual", 2, 0, 0)) == "Medium"


def test_label_boundaries_0749_0750():
    assert confidence_label(adj(0.749, "manual", 2, 0, 0)) == "Medium"
    assert confidence_label(adj(0.750, "manual", 2, 0, 0)) == "High"


def test_n4_delta_zero_vs_n5_delta():
    # n=4 -> delta 0
    assert adj(0.50, "manual", 4, 0, 0) == Decimal("0.50")
    # n=5 all helpful -> delta = (1.0-0.5)*0.20 = 0.10
    assert adj(0.50, "manual", 5, 0, 0) == Decimal("0.60")


def test_curated_ceiling_055():
    assert adj(0.60, "curated", 100, 0, 0) == Decimal("0.55")


def test_manual_public_tsb_ceilings():
    assert adj(0.90, "manual", 100, 0, 0) == Decimal("0.75")
    assert adj(0.90, "public_tsb", 100, 0, 0) == Decimal("0.85")


def test_floor_005():
    assert adj(0.05, "manual", 0, 5, 0) == Decimal("0.05")


# --- retirement (§4.3) ---

def test_flag_rate():
    assert flag_rate(1, 1, 0) == Decimal("0")
    assert flag_rate(1, 1, 2) == Decimal("0.500")


def test_auto_retire_4_flags_100pct_no_retire():
    assert should_auto_retire(4, Decimal("1.0")) is False


def test_auto_retire_5_flags_50pct_retire():
    assert should_auto_retire(5, Decimal("0.50")) is True


def test_auto_retire_5_flags_below_20pct_no_retire():
    assert should_auto_retire(5, Decimal("0.10")) is False


# --- normalization (§4.5 GET) ---

def test_normalize_codes_trim_upper_dedupe_drop_invalid():
    assert _normalize_codes([" p0301 ", "P0301", "p0300", "bad", "C0035", "p0171"]) == [
        "P0301", "P0300", "C0035", "P0171",
    ]


def test_normalize_codes_none_left():
    assert _normalize_codes(["bad", "also_bad"]) == []


# --- schemas ---

def test_feedback_request_requires_flag_reason_when_flagged():
    with pytest.raises(Exception):
        RepairHintFeedbackRequest(verdict="flagged")
    ok = RepairHintFeedbackRequest(verdict="flagged", flag_reason="unsafe")
    assert ok.flag_reason == "unsafe"


def test_feedback_request_note_max_500():
    with pytest.raises(Exception):
        RepairHintFeedbackRequest(verdict="helpful", note="x" * 501)


def test_feedback_request_verdict_enum():
    with pytest.raises(Exception):
        RepairHintFeedbackRequest(verdict="maybe")


def test_repair_hint_out_requires_computed_confidence():
    out = RepairHintOut(
        id="h1",
        code="P0301",
        title="t",
        description="d",
        base_confidence=0.6,
        driveability="caution",
        provenance_type="curated",
        status="published",
        version=1,
        reviewed_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        recommended_actions=["a"],
        confidence=Decimal("0.55"),
        helpful_count=2,
        not_helpful_count=0,
        flag_count=0,
    )
    assert out.confidence == 0.55
    assert out.helpful_count == 2
    assert out.not_helpful_count == 0
    assert out.flag_count == 0


# --- seed invariants (§4.4 publish gate) ---

def test_seed_publish_gate_and_draft():
    seed = json.loads(
        (Path(__file__).resolve().parent.parent / "app/data/repair_hints.json").read_text()
    )
    required = (
        "authored_by", "reviewed_by", "reviewed_at", "review_notes", "source_ref",
        "confidence_rationale", "disclaimer",
    )

    def passes(row):
        if any(not str(row.get(k) or "").strip() for k in required):
            return False
        return "not a verified procedure" in str(row.get("confidence_rationale") or "").lower()

    codes = {row["code"]: row for row in seed}
    assert "P0300" in codes
    assert not passes(codes["P0300"]), "P0300 should be draft (missing reviewer)"
    for row in seed:
        if passes(row):
            assert "not a verified procedure" in row["confidence_rationale"].lower()


def test_seed_filters_unknown_authored_by_to_none():
    """AUT-2116 regression: seed must not insert authored_by='system' (FK violation)."""
    import types

    import sqlalchemy as sa

    import alembic
    from alembic import context
    from pathlib import Path
    import importlib.util

    _path = Path(__file__).resolve().parents[1] / "alembic" / "versions" / "aut402_repair_hints.py"
    _spec = importlib.util.spec_from_file_location("_aut402_repair_hints", _path)
    m = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(m)

    context.is_offline_mode = lambda: False

    class FakeConn:
        def __init__(self):
            self.values = None
            self.scalars = {"count": 0, "users": []}

        def execute(self, stmt, *a, **kw):
            text = str(stmt)
            if "count(*) FROM repair_hints" in text:
                return types.SimpleNamespace(scalar=lambda: self.scalars["count"])
            if "SELECT id FROM users" in text:
                return [(u,) for u in self.scalars["users"]]
            return self

        def insert(self):  # not used; _hints.insert() called directly
            return self

    conn = FakeConn()
    alembic.op.get_bind = lambda: conn

    class FakeInspector:
        def get_table_names(self):
            return ["repair_hints", "users", "diagnostics", "repair_hint_feedback"]

        def get_columns(self, t):
            return [{"name": "obd_codes"}]

        def get_indexes(self, t):
            return ["uq_repair_hint_feedback_diag", "uq_repair_hint_feedback_nodiag"]

        def get_unique_constraints(self, t):
            return []

    orig_inspect = sa.inspect
    sa.inspect = lambda bind: FakeInspector()

    original_insert = m._hints.insert

    class FakeInsert:
        def values(self, v):
            conn.values = v
            return self

    m._hints.insert = lambda: FakeInsert()

    try:
        m.upgrade()
    except Exception:
        pass
    finally:
        alembic.op.get_bind = lambda: None
        sa.inspect = orig_inspect
        m._hints.insert = original_insert

    vals = conn.values
    assert vals is not None and len(vals) > 0, "seed values not captured"
    for v in vals:
        assert v.get("authored_by") != "system", f"authored_by='system' leaked: {v.get('authored_by')}"
        assert v.get("authored_by") in (None, "autobrain"), v.get("authored_by")
