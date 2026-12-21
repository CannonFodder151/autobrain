"""AUT-402 backend tests: Repair Intelligence Layer (PRD §4.3/4.5)."""
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import json, pytest
from app.schemas.repair_hint import (RepairHintFeedbackRequest, RepairHintOut, compute_adjusted_confidence, confidence_label, flag_rate, should_auto_retire)
from app.api.v1.repair_hints import _normalize_codes
def adj(b, p, h, n, f): return compute_adjusted_confidence(b, p, h, n, f)
def test_label_0449_0450():
    assert confidence_label(adj(0.449, "manual", 2, 0, 0)) == "Low"
    assert confidence_label(adj(0.450, "manual", 2, 0, 0)) == "Medium"
def test_label_0749_0750():
    assert confidence_label(adj(0.749, "manual", 2, 0, 0)) == "Medium"
    assert confidence_label(adj(0.750, "manual", 2, 0, 0)) == "High"
def test_n4_vs_n5():
    assert adj(0.50, "manual", 4, 0, 0) == Decimal("0.50")
    assert adj(0.50, "manual", 5, 0, 0) == Decimal("0.60")
def test_curated_ceiling(): assert adj(0.60, "curated", 100, 0, 0) == Decimal("0.55")
def test_ceilings(): assert adj(0.90, "manual", 100, 0, 0) == Decimal("0.75"); assert adj(0.90, "public_tsb", 100, 0, 0) == Decimal("0.85")
def test_floor(): assert adj(0.05, "manual", 0, 5, 0) == Decimal("0.05")
def test_flag_rate(): assert flag_rate(1, 1, 0) == Decimal("0"); assert flag_rate(1, 1, 2) == Decimal("0.500")
def test_retire_4_no(): assert should_auto_retire(4, Decimal("1.0")) is False
def test_retire_5_yes(): assert should_auto_retire(5, Decimal("0.50")) is True
def test_retire_5_low_no(): assert should_auto_retire(5, Decimal("0.10")) is False
def test_normalize(): assert _normalize_codes([" p0301 ", "P0301", "p0300", "bad", "C0035", "p0171"]) == ["P0301", "P0300", "C0035", "P0171"]; assert _normalize_codes(["bad", "x"]) == []
def test_feedback_flag_reason_required():
    with pytest.raises(Exception): RepairHintFeedbackRequest(verdict="flagged")
    assert RepairHintFeedbackRequest(verdict="flagged", flag_reason="unsafe").flag_reason == "unsafe"
def test_note_max():
    with pytest.raises(Exception): RepairHintFeedbackRequest(verdict="helpful", note="x" * 501)
def test_verdict_enum():
    with pytest.raises(Exception): RepairHintFeedbackRequest(verdict="maybe")
def test_out_confidence():
    out = RepairHintOut(id="h1", code="P0301", title="t", description="d", base_confidence=0.6, driveability="caution", provenance_type="curated", status="published", version=1, reviewed_at=datetime(2026, 1, 1, tzinfo=timezone.utc), recommended_actions=["a"], confidence=Decimal("0.55"), helpful_count=2, not_helpful_count=0, flag_count=0)
    assert out.confidence == 0.55
def test_seed_gate():
    seed = json.loads((Path(__file__).resolve().parent.parent / "app/data/repair_hints.json").read_text())
    required = ("authored_by","reviewed_by","reviewed_at","review_notes","source_ref","confidence_rationale","disclaimer")
    def passes(r):
        if any(not str(r.get(k) or "").strip() for k in required): return False
        return "not a verified procedure" in str(r.get("confidence_rationale") or "").lower()
    codes = {r["code"]: r for r in seed}
    assert not passes(codes["P0300"])
    for r in seed:
        if passes(r): assert "not a verified procedure" in r["confidence_rationale"].lower()
