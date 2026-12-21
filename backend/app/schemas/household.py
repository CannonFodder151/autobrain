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
    role: str  # viewer
    status: str  # pending/accepted
    email: Optional[str] = None  # only exposed to the household owner


class HouseholdInviteCreate(BaseModel):
    email: EmailStr = Field(min_length=3, max_length=255)
    role: str = Field(default="viewer")


class HouseholdInviteOut(BaseModel):
    """A pending household invite as seen by the invitee."""

    id: str
    household_id: str
    household_name: str
    inviter_name: str
    role: str
    status: str  # pending
    created_at: datetime


class HouseholdVehicleLink(BaseModel):
    vehicle_id: str
