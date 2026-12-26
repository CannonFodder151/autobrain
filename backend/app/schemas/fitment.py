"""Fitment lookup schemas (AUT-2047).

Unified fitment result across VIN, license plate, and OBD2 sources.
"""

from typing import Any

from pydantic import BaseModel, Field


class FitmentRequest(BaseModel):
    vin: str | None = Field(default=None, min_length=5, max_length=17)
    plate: str | None = Field(default=None, min_length=1, max_length=16)
    state: str | None = Field(default=None, max_length=8)
    obd2_vin: str | None = Field(default=None, min_length=5, max_length=17)


class FitmentResult(BaseModel):
    source: str  # "vin" | "plate" | "obd2"
    method: str  # "provider" | "heuristic" | "decoded"
    year: int | None = None
    make: str | None = None
    model: str | None = None
    engine: str | None = None
    transmission: str | None = None
    body_type: str | None = None
    colour: str | None = None
    vin: str | None = None
    plate: str | None = None
    state: str | None = None
    confidence: str = "low"  # "high" | "medium" | "low"
    matched: str | None = None
    error: str | None = None


class FitmentResponse(BaseModel):
    results: list[FitmentResult]
    primary: FitmentResult | None = None
    consistent: bool = False  # all sources agree on (make, model, year)
    metadata: dict[str, Any] = Field(default_factory=dict)
