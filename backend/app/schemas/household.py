"""Household schemas."""

from datetime import datetime

from pydantic import BaseModel, Field


class HouseholdCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class HouseholdUpdate(BaseModel):
    name: str | None = None


class HouseholdOut(BaseModel):
    id: str
    name: str
    owner_user_id: str
    vehicle_count: int = 0
    member_count: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class HouseholdMemberOut(BaseModel):
    id: str
    user_id: str
    display_name: str
    role: str = "viewer"
    status: str = "pending"
    accepted_at: datetime | None = None

    model_config = {"from_attributes": True}


class HouseholdVehicleAdd(BaseModel):
    vehicle_id: str


class HouseholdInviteCreate(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    role: str = "viewer"


class HouseholdInviteOut(BaseModel):
    id: str
    household_id: str
    household_name: str
    email: str
    status: str = "pending"
    invited_by: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class HouseholdDashboardTotals(BaseModel):
    fuel: float = 0
    service: float = 0
    mods: float = 0
    tco: float = 0
    total_km: float = 0


class HouseholdMonthlySpend(BaseModel):
    month: str
    fuel: float = 0
    service: float = 0
    mod: float = 0


class HouseholdVehicleSpend(BaseModel):
    vehicle_id: str
    nickname: str
    fuel: float = 0
    service: float = 0
    mods: float = 0
    tco: float = 0


class HouseholdDashboard(BaseModel):
    totals: HouseholdDashboardTotals
    monthly: list[HouseholdMonthlySpend] = []
    vehicles: list[HouseholdVehicleSpend] = []
