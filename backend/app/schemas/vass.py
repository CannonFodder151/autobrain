"""VASS API schemas."""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field


class VASRuleOut(BaseModel):
    id: str
    standard_ref: str
    standard_section: Optional[str] = None
    standard_title: Optional[str] = None
    default_status: str
    conditions: Optional[str] = None
    notes: Optional[str] = None


class VASCheckRequest(BaseModel):
    mod_category: str = Field(min_length=1, max_length=60)
    mod_name: str = Field(min_length=1, max_length=120)
    vehicle_class: str = Field(min_length=1, max_length=30)
    mod_description: Optional[str] = None


class VASCheckResponse(BaseModel):
    status: str
    matched_rules: list[VASRuleOut] = Field(default_factory=list)
    applied_standards: list[str] = Field(default_factory=list)
    conditions: list[str] = Field(default_factory=list)
    notes: str = ""
    checked_at: datetime

    model_config = {"from_attributes": True}


class VASRuleCreate(BaseModel):
    mod_category: str = Field(min_length=1, max_length=60)
    mod_name: str = Field(min_length=1, max_length=120)
    mod_description: Optional[str] = None
    vehicle_class: str = Field(min_length=1, max_length=30)
    standard_type: str = Field(min_length=1, max_length=10)
    standard_ref: str = Field(min_length=1, max_length=40)
    standard_section: Optional[str] = Field(default=None, max_length=80)
    standard_title: Optional[str] = Field(default=None, max_length=200)
    default_status: str = Field(min_length=1, max_length=20)
    conditions: Optional[str] = None
    notes: Optional[str] = None
    is_active: bool = True


class VASRuleUpdate(BaseModel):
    mod_category: Optional[str] = Field(default=None, min_length=1, max_length=60)
    mod_name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    mod_description: Optional[str] = None
    vehicle_class: Optional[str] = Field(default=None, min_length=1, max_length=30)
    standard_type: Optional[str] = Field(default=None, min_length=1, max_length=10)
    standard_ref: Optional[str] = Field(default=None, min_length=1, max_length=40)
    standard_section: Optional[str] = Field(default=None, max_length=80)
    standard_title: Optional[str] = Field(default=None, max_length=200)
    default_status: Optional[str] = Field(default=None, min_length=1, max_length=20)
    conditions: Optional[str] = None
    notes: Optional[str] = None
    is_active: Optional[bool] = None
