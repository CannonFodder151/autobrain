"""Cart schemas (AUT-2106)."""

from datetime import datetime

from pydantic import BaseModel, Field

class CartItemCreate(BaseModel):
    vehicle_id: str
    product_id: str = Field(min_length=1, max_length=64)
    product_name: str = Field(min_length=1, max_length=255)
    price: float = Field(default=0.0, ge=0)
    quantity: int = Field(default=1, ge=1)

class CartItemUpdate(BaseModel):
    product_name: str | None = Field(default=None, min_length=1, max_length=255)
    price: float | None = Field(default=None, ge=0)
    quantity: int | None = Field(default=None, ge=1)

class CartItemOut(BaseModel):
    id: str
    user_id: str
    vehicle_id: str
    product_id: str
    product_name: str
    price: float
    quantity: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}

class CartOut(BaseModel):
    items: list[CartItemOut]
    total: float
