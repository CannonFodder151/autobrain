"""Explainable service-plan API schemas (AUT-400 Phase 0)."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field


BasisSignal = Literal[
    "mileage",
    "time",
    "service_history",
    "make_interval",
    "diagnostic",
]
SuggestionPriority = Literal["normal", "safety"]
SuggestionSource = Literal["ai", "rule_fallback"]


class PlanBasisItem(BaseModel):
    signal: BasisSignal
    explanation: str
    value: str


class DiagnosticRef(BaseModel):
    id: str
    severity: str


class ServicePlanSuggestion(BaseModel):
    service_type: str
    priority: SuggestionPriority = "normal"
    next_due_km: int
    next_due_date: date
    due_in_km: int
    due_in_days: int
    confidence: float
    confidence_basis: Literal["heuristic"] = "heuristic"
    source: SuggestionSource
    rationale: str
    basis: list[PlanBasisItem] = Field(min_length=1)
    diagnostic_refs: list[DiagnosticRef] | None = None


class ServicePlanResponse(BaseModel):
    vehicle_id: str
    generated_at: datetime
    odometer_km: int
    plan_version: int = 1
    suggestions: list[ServicePlanSuggestion]
