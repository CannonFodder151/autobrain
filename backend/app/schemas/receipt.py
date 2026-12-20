"""Receipt and OCR schemas."""

from datetime import date, datetime

from pydantic import BaseModel, Field, field_validator

DateValue = date

class ReceiptOut(BaseModel):
    id: str
    vehicle_id: str
    original_name: str | None
    ocr_status: str
    extracted: str | None
    vendor: str | None
    total: float | None
    tax: float | None
    currency: str
    invoice_date: str | None
    created_at: datetime

    model_config = {"from_attributes": True}

class ExtractedItemIn(BaseModel):
    kind: str = "part"
    name: str = Field(min_length=1, max_length=255)
    quantity: int = Field(default=1, ge=1)
    unit_cost: float = Field(default=0.0, ge=0)
    warranty_months: int | None = Field(default=None, ge=0)

    @field_validator("kind")
    @classmethod
    def _kind_in_set(cls, v: str) -> str:
        v = (v or "part").strip().lower()
        if v not in ("part", "labour", "item"):
            raise ValueError("kind must be one of part, labour, item")
        return v

class ExtractedItemOut(BaseModel):
    id: str
    kind: str
    name: str
    quantity: int
    unit_cost: float
    warranty_months: int | None
    applied_to_service: bool

    model_config = {"from_attributes": True}

class ReceiptDetailOut(ReceiptOut):
    items: list[ExtractedItemOut] = []

class ReceiptUpdate(BaseModel):
    vendor: str | None = Field(default=None, max_length=255)
    total: float | None = Field(default=None, ge=0)
    tax: float | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, max_length=8)
    invoice_date: str | None = Field(default=None, max_length=40)
    items: list[ExtractedItemIn] | None = None

class ExtractionResult(BaseModel):
    vendor: str | None = None
    invoice_date: str | None = None
    total: float | None = None
    tax: float | None = None
    currency: str = "AUD"
    items: list[dict]
    next_recommended_service: str | None = None
    warranty_notes: str | None = None

class ApplyToServiceRequest(BaseModel):
    service_type: str = Field(default="custom", max_length=60)
    service_date: date | None = None
    odometer_km: int = Field(default=0, ge=0)
    workshop: str | None = Field(default=None, max_length=255)
    description: str | None = None
    cost: float | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, max_length=8)
    notes: str | None = None
    add_parts_to_inventory: bool = True

    @field_validator("service_type")
    @classmethod
    def _trim_service_type(cls, v: str) -> str:
        v = (v or "custom").strip()
        if not v:
            raise ValueError("service_type must not be empty")
        return v

class ApplyToFuelRequest(BaseModel):
    date: DateValue | None = None
    fill_date: DateValue | None = None
    odometer_km: int = Field(ge=0)
    litres: float = Field(gt=0)
    price_per_litre: float | None = Field(default=None, gt=0)
    total: float | None = Field(default=None, gt=0)
    total_cost: float | None = Field(default=None, gt=0)
    station: str | None = Field(default=None, max_length=120)
    fuel_type: str | None = Field(default=None, max_length=16)
    is_full_tank: bool = True
    notes: str | None = None
