"""Household (multi-vehicle) schemas (AUT-404)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, EmailStr


class HouseholdCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class HouseholdMemberOut(BaseModel):
    """Member as seen by a viewer: no emails unless owner."""

    user_id: str
    display_name: str
    role: Literal["viewer"]
    status: Literal["pending", "accepted"]
    accepted_at: datetime | None = None

    model_config = {"from_attributes": True}


class HouseholdMemberOwnerOut(HouseholdMemberOut):
    """Owner-only member view: includes email and invitee email for pending."""

    email: str


class HouseholdVehicleOut(BaseModel):
    vehicle_id: str
    nickname: str
    shared: bool = False


class HouseholdOut(BaseModel):
    id: str
    name: str
    owner_user_id: str
    vehicles: list[HouseholdVehicleOut] = []
    members: list[HouseholdMemberOut] = []
    created_at: datetime

    model_config = {"from_attributes": True}


class HouseholdInviteCreate(BaseModel):
    email: EmailStr = Field(min_length=3, max_length=255)
    role: Literal["viewer"] = "viewer"


class HouseholdInviteOut(BaseModel):
    id: str
    household_id: str
    household_name: str
    invitee_user_id: str
    invitee_display_name: str
    role: Literal["viewer"]
    status: Literal["pending", "accepted"]
    created_at: datetime

    model_config = {"from_attributes": True}


class DashboardVehicle(BaseModel):
    vehicle_id: str
    nickname: str
    fuel: float
    service: float
    mods: float
    tco: float


class DashboardOut(BaseModel):
    totals: dict[str, float]
    monthly: list[dict]
    vehicles: list[DashboardVehicle]
