"""Household multi-vehicle sharing schemas (AUT-404)."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, EmailStr, Field


class HouseholdCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class HouseholdOut(BaseModel):
    id: str
    name: str
    owner_user_id: str
    created_at: datetime
    updated_at: datetime
    model_config = {"from_attributes": True}


class HouseholdMemberOut(BaseModel):
    id: str
    user_id: str
    display_name: str
    role: str
    status: str
    email: Optional[str] = None


class HouseholdInviteCreate(BaseModel):
    email: EmailStr = Field(min_length=3, max_length=255)
    role: str = Field(default="viewer")


class HouseholdInviteOut(BaseModel):
    id: str
    household_id: str
    household_name: str
    inviter_name: str
    role: str
    status: str
    created_at: datetime


class HouseholdVehicleLink(BaseModel):
    vehicle_id: str
