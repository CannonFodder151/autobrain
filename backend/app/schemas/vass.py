"""VASS API schemas (AUT-2482)."""

from datetime import datetime

from pydantic import BaseModel


class VASCheckRequest(BaseModel):
    mod_category: str
    mod_name: str
    vehicle_class: str
    mod_description: str | None = None


class VASRuleOut(BaseModel):
    id: str
    mod_category: str
    mod_name: str
    mod_description: str | None = None
    vehicle_class: str
    standard_type: str
    standard_ref: str
    standard_section: str | None = None
    standard_title: str | None = None
    default_status: str
    conditions: str | None = None
    notes: str | None = None
    is_active: bool


class VASCheckResponse(BaseModel):
    status: str
    matched_rules: list[dict] = []
    applied_standards: list[str] = []
    conditions: list[str] = []
    notes: str = ""
    checked_at: datetime | None = None
