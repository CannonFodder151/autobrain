"""Repair Intelligence Layer schemas (AUT-402 / §4.5)."""
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal
from pydantic import BaseModel, Field, model_validator

_CEILING = {"curated": Decimal("0.55"), "manual": Decimal("0.75"), "public_tsb": Decimal("0.85")}


def _round3(value):
    return Decimal(str(value)).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)


def compute_adjusted_confidence(base_confidence, provenance_type, helpful, not_helpful, flags):
    n = helpful + not_helpful
    delta = ((Decimal(str(helpful)) / Decimal(str(n)) - Decimal("0.5")) * Decimal("0.20")) if n >= 5 else Decimal("0")
    base = Decimal(str(base_confidence))
    ceiling = _CEILING.get(provenance_type, Decimal("0.75"))
    return _round3(max(Decimal("0.05"), min(ceiling, base + delta)))


def confidence_label(confidence):
    if confidence >= Decimal("0.75"):
        return "High"
    if confidence >= Decimal("0.45"):
        return "Medium"
    return "Low"


def flag_rate(helpful, not_helpful, flags):
    total = helpful + not_helpful + flags
    return Decimal("0") if total == 0 else Decimal(str(flags)) / Decimal(str(total))


def should_auto_retire(flags, flag_rate):
    return flags >= 5 and flag_rate > Decimal("0.20")


Verdict = Literal["helpful", "not_helpful", "flagged"]
FlagReason = Literal["wrong_fix", "unsafe", "wrong_code", "other"]


class RepairHintFeedbackRequest(BaseModel):
    verdict: Verdict
    diagnostic_id: str | None = None
    flag_reason: FlagReason | None = None
    note: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _flag_reason_required_when_flagged(self):
        if self.verdict == "flagged" and not self.flag_reason:
            raise ValueError("flag_reason is required when verdict is flagged")
        return self


class RepairHintOut(BaseModel):
    id: str
    code: str
    title: str
    description: str
    base_confidence: float
    driveability: str
    provenance_type: str
    status: str
    version: int
    authored_by: str | None = None
    reviewed_by: str | None = None
    reviewed_at: datetime | None = None
    review_notes: str | None = None
    recommended_actions: list[str] = []
    source_ref: str | None = None
    confidence_rationale: str | None = None
    disclaimer: str | None = None
    confidence: float
    helpful_count: int = 0
    not_helpful_count: int = 0
    flag_count: int = 0
    model_config = {"from_attributes": True}


class RepairHintFeedbackOut(BaseModel):
    hint_id: str
    verdict: str
    helpful_count: int
    not_helpful_count: int
    flag_count: int
