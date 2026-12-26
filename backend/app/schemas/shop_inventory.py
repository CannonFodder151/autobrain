"""Schemas for the AutoBrain Shop inventory (AUT-2404)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

MOVEMENT_REASONS = Literal["purchase", "sale", "adjustment", "return", "waste"]


class ShopInventoryItemCreate(BaseModel):
    sku: str | None = Field(default=None, max_length=120)
    name: str = Field(min_length=1, max_length=255)
    category: str = Field(default="other", max_length=60)
    quantity: int = Field(default=0, ge=0)
    reorder_point: int = Field(default=0, ge=0)
    unit_cost: float = Field(default=0.0, ge=0)
    unit_price: float = Field(default=0.0, ge=0)
    supplier: str | None = Field(default=None, max_length=255)
    location: str | None = Field(default=None, max_length=120)
    notes: str | None = None
    is_active: bool = True


class ShopInventoryItemUpdate(BaseModel):
    sku: str | None = Field(default=None, max_length=120)
    name: str | None = Field(default=None, min_length=1, max_length=255)
    category: str | None = Field(default=None, max_length=60)
    quantity: int | None = Field(default=None, ge=0)
    reorder_point: int | None = Field(default=None, ge=0)
    unit_cost: float | None = Field(default=None, ge=0)
    unit_price: float | None = Field(default=None, ge=0)
    supplier: str | None = Field(default=None, max_length=255)
    location: str | None = Field(default=None, max_length=120)
    notes: str | None = None
    is_active: bool | None = None


class ShopInventoryItemOut(BaseModel):
    id: str
    sku: str | None
    name: str
    category: str
    quantity: int
    reorder_point: int
    unit_cost: float
    unit_price: float
    supplier: str | None
    location: str | None
    notes: str | None
    is_active: bool
    low_stock: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ShopInventoryMovementCreate(BaseModel):
    delta: int
    reason: MOVEMENT_REASONS = "adjustment"
    reference: str | None = Field(default=None, max_length=120)
    notes: str | None = None


class ShopInventoryMovementOut(BaseModel):
    id: str
    item_id: str
    delta: int
    reason: str
    reference: str | None
    notes: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class ShopInventoryLowStock(BaseModel):
    id: str
    sku: str | None
    name: str
    category: str
    quantity: int
    reorder_point: int

    model_config = {"from_attributes": True}
