"""OBD-II code, live session and snapshot schemas."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ObdCodeCreate(BaseModel):
    code: str = Field(min_length=1, max_length=16)
    description: str | None = None
    source: str = Field(default="obd", pattern="^(obd|manual)$")


class ObdCodeUpdate(BaseModel):
    description: str | None = None
    is_resolved: bool | None = None


class ObdCodeOut(BaseModel):
    id: str
    vehicle_id: str
    code: str
    description: str | None
    source: str
    is_resolved: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class ObdVinRequest(BaseModel):
    vin: str = Field(min_length=5, max_length=17)


class ObdSettingsOut(BaseModel):
    enabled: bool
    auto_connect: bool


class PartRecommendation(BaseModel):
    code: str
    name: str
    part_number: str | None = None
    sku: str | None = None
    category: str = "replacement"
    estimated_cost: float | None = None
    fitment_confidence: float
    fitment_basis: str
    fitment_reason: str

    model_config = {"from_attributes": True}


class ObdRecommendationsOut(BaseModel):
    vehicle_id: str
    recommendations: list[PartRecommendation]
    fitment_basis: str
    fitment_reason: str

    model_config = {"from_attributes": True}


class AddToCartRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    part_number: str | None = None
    sku: str | None = None
    category: str = "replacement"
    estimated_cost: float | None = None
    quantity: int = Field(default=1, ge=1)


class AddToCartOut(BaseModel):
    part_id: str
    name: str
    vehicle_id: str
    cart_url: str
    message: str

    model_config = {"from_attributes": True}


class ObdCodesReadRequest(BaseModel):
    codes: list[str] = Field(min_length=1, max_length=100)


class ObdClearedCode(BaseModel):
    code: str
    description: str


class ObdClearOut(BaseModel):
    cleared: int
    codes: list[ObdClearedCode]


class LiveSampleIn(BaseModel):
    captured_at: datetime | None = None
    rpm: float | None = None
    speed: float | None = None
    coolant: float | None = None
    load: float | None = None
    maf: float | None = None
    throttle: float | None = None
    iat: float | None = None
    lat: float | None = None
    lng: float | None = None


class LiveSamplesIn(BaseModel):
    samples: list[LiveSampleIn] = Field(min_length=1, max_length=1000)


class LiveSampleOut(BaseModel):
    id: str
    session_id: str
    captured_at: datetime
    rpm: float | None
    speed: float | None
    coolant: float | None
    load: float | None
    maf: float | None
    throttle: float | None
    iat: float | None
    lat: float | None
    lng: float | None

    model_config = {"from_attributes": True}


class ObdSessionOut(BaseModel):
    id: str
    vehicle_id: str
    status: str
    started_at: datetime
    ended_at: datetime | None

    model_config = {"from_attributes": True}


class FreezeFrameIn(BaseModel):
    dtc: str = Field(min_length=1, max_length=16)
    captured_at: datetime | None = None
    rpm: float | None = None
    speed: float | None = None
    coolant: float | None = None
    load: float | None = None
    maf: float | None = None
    throttle: float | None = None
    iat: float | None = None


class FreezeFrameOut(BaseModel):
    id: str
    vehicle_id: str
    dtc: str
    captured_at: datetime
    rpm: float | None
    speed: float | None
    coolant: float | None
    load: float | None
    maf: float | None
    throttle: float | None
    iat: float | None


class ReadinessIn(BaseModel):
    mil: bool
    dtc_count: int = Field(ge=0, le=1000)
    ready: bool
    monitors: dict[str, Any] = Field(default_factory=dict)
    captured_at: datetime | None = None


class ReadinessOut(BaseModel):
    id: str
    vehicle_id: str
    mil: bool
    dtc_count: int
    ready: bool
    monitors: dict[str, Any]
    captured_at: datetime


class Mode6ItemIn(BaseModel):
    mid: str | int
    tid: str | int
    value: float | None = None
    raw: str | int | float | None = None


class Mode6Out(BaseModel):
    id: str
    vehicle_id: str
    mid: str
    tid: str
    value: float | None
    raw: str | None
    captured_at: datetime
