"""Cart routes (AUT-2106).

Per-user shopping cart over vehicles the user can access. The cart persists
cart-item rows server-side so it survives restarts and works across devices.
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_write
from app.db.session import get_db
from app.models.cart import CartItem
from app.models.user import User
from app.models.vehicle import Vehicle
from app.schemas.cart import CartItemCreate, CartItemOut, CartItemUpdate, CartOut

router = APIRouter(prefix="/cart", tags=["cart"])

def _totals(rows: list[CartItem]) -> tuple[float, list[CartItemOut]]:
    items = [CartItemOut.model_validate(r) for r in rows]
    total = sum(i.price * i.quantity for i in items)
    return total, items

@router.get("", response_model=CartOut)
async def get_cart(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> CartOut:
    rows = await db.scalars(
        select(CartItem).where(CartItem.user_id == user.id).order_by(CartItem.created_at)
    )
    total, items = _totals(list(rows))
    return CartOut(items=items, total=round(total, 2))

@router.post("/items", response_model=CartItemOut, status_code=201)
async def add_to_cart(
    payload: CartItemCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> CartItem:
    vehicle = await db.get(Vehicle, payload.vehicle_id)
    if not vehicle or vehicle.user_id != user.id:
        # Only the owner can add; shared access does not mutate the owner's cart.
        raise HTTPException(status_code=404, detail="Vehicle not found")

    # Idempotent: re-adding an existing product increments quantity.
    existing = await db.scalar(
        select(CartItem).where(
            CartItem.user_id == user.id,
            CartItem.vehicle_id == payload.vehicle_id,
            CartItem.product_id == payload.product_id,
        )
    )
    if existing:
        existing.quantity += payload.quantity
        existing.product_name = payload.product_name
        existing.price = payload.price
        await db.commit()
        await db.refresh(existing)
        return existing

    item = CartItem(
        user_id=user.id,
        vehicle_id=payload.vehicle_id,
        product_id=payload.product_id,
        product_name=payload.product_name,
        price=payload.price,
        quantity=payload.quantity,
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return item

@router.patch("/items/{item_id}", response_model=CartItemOut)
async def update_cart_item(
    item_id: str,
    payload: CartItemUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> CartItem:
    item = await db.get(CartItem, item_id)
    if not item or item.user_id != user.id:
        raise HTTPException(status_code=404, detail="Cart item not found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(item, key, value)
    await db.commit()
    await db.refresh(item)
    return item

@router.delete("/items/{item_id}", status_code=204)
async def remove_cart_item(
    item_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> None:
    item = await db.get(CartItem, item_id)
    if not item or item.user_id != user.id:
        raise HTTPException(status_code=404, detail="Cart item not found")
    await db.delete(item)
    await db.commit()

@router.delete("", status_code=204)
async def clear_cart(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> None:
    rows = await db.scalars(select(CartItem).where(CartItem.user_id == user.id))
    for row in rows:
        await db.delete(row)
    await db.commit()
