"""Shop inventory tracking API (AUT-2404)."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, require_write
from app.models.shop_inventory import ShopInventoryItem, ShopInventoryMovement
from app.models.user import User
from app.schemas.shop_inventory import (
    ShopInventoryItemCreate,
    ShopInventoryItemOut,
    ShopInventoryItemUpdate,
    ShopInventoryLowStock,
    ShopInventoryMovementCreate,
    ShopInventoryMovementOut,
)

router = APIRouter(prefix="/shop/inventory", tags=["shop-inventory"])


def _low_stock(item: ShopInventoryItem) -> bool:
    return item.quantity <= item.reorder_point


@router.get("", response_model=list[ShopInventoryItemOut])
async def list_items(
    q: str | None = Query(default=None, max_length=200),
    category: str | None = Query(default=None),
    low_stock_only: bool = Query(default=False),
    active_only: bool = Query(default=True),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[ShopInventoryItem]:
    stmt = select(ShopInventoryItem)
    if active_only:
        stmt = stmt.where(ShopInventoryItem.is_active.is_(True))
    if category:
        stmt = stmt.where(ShopInventoryItem.category == category)
    if q:
        stmt = stmt.where(ShopInventoryItem.name.ilike(f"%{q}%"))
    if low_stock_only:
        stmt = stmt.where(ShopInventoryItem.quantity <= ShopInventoryItem.reorder_point)
    stmt = stmt.order_by(ShopInventoryItem.name)
    rows = (await db.execute(stmt)).scalars().all()
    out = []
    for r in rows:
        data = ShopInventoryItemOut.model_validate(r)
        data.low_stock = _low_stock(r)
        out.append(data)
    return out


@router.get("/low-stock", response_model=list[ShopInventoryLowStock])
async def low_stock_items(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[ShopInventoryLowStock]:
    stmt = (
        select(ShopInventoryItem)
        .where(ShopInventoryItem.is_active.is_(True))
        .where(ShopInventoryItem.quantity <= ShopInventoryItem.reorder_point)
        .order_by(ShopInventoryItem.quantity)
    )
    rows = (await db.execute(stmt)).scalars().all()
    return [ShopInventoryLowStock.model_validate(r) for r in rows]


@router.get("/{item_id}", response_model=ShopInventoryItemOut)
async def get_item(
    item_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ShopInventoryItemOut:
    item = await db.get(ShopInventoryItem, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Inventory item not found")
    data = ShopInventoryItemOut.model_validate(item)
    data.low_stock = _low_stock(item)
    return data


@router.post("", response_model=ShopInventoryItemOut, status_code=201)
async def create_item(
    payload: ShopInventoryItemCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> ShopInventoryItemOut:
    item = ShopInventoryItem(**payload.model_dump())
    db.add(item)
    await db.flush()
    if payload.quantity > 0:
        db.add(
            ShopInventoryMovement(
                item_id=item.id,
                delta=payload.quantity,
                reason="purchase",
                notes="Initial stock",
            )
        )
    await db.commit()
    await db.refresh(item)
    data = ShopInventoryItemOut.model_validate(item)
    data.low_stock = _low_stock(item)
    return data


@router.patch("/{item_id}", response_model=ShopInventoryItemOut)
async def update_item(
    item_id: str,
    payload: ShopInventoryItemUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> ShopInventoryItemOut:
    item = await db.get(ShopInventoryItem, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Inventory item not found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(item, key, value)
    await db.commit()
    await db.refresh(item)
    data = ShopInventoryItemOut.model_validate(item)
    data.low_stock = _low_stock(item)
    return data


@router.delete("/{item_id}", status_code=204)
async def delete_item(
    item_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> None:
    item = await db.get(ShopInventoryItem, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Inventory item not found")
    await db.delete(item)
    await db.commit()


@router.post("/{item_id}/movements", response_model=ShopInventoryItemOut)
async def add_movement(
    item_id: str,
    payload: ShopInventoryMovementCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> ShopInventoryItemOut:
    item = await db.get(ShopInventoryItem, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Inventory item not found")
    if item.quantity + payload.delta < 0:
        raise HTTPException(status_code=400, detail="Insufficient stock")
    item.quantity += payload.delta
    db.add(
        ShopInventoryMovement(
            item_id=item_id,
            delta=payload.delta,
            reason=payload.reason,
            reference=payload.reference,
            notes=payload.notes,
        )
    )
    await db.commit()
    await db.refresh(item)
    data = ShopInventoryItemOut.model_validate(item)
    data.low_stock = _low_stock(item)
    return data


@router.get("/{item_id}/movements", response_model=list[ShopInventoryMovementOut])
async def list_movements(
    item_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[ShopInventoryMovementOut]:
    item = await db.get(ShopInventoryItem, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Inventory item not found")
    stmt = (
        select(ShopInventoryMovement)
        .where(ShopInventoryMovement.item_id == item_id)
        .order_by(ShopInventoryMovement.created_at.desc())
    )
    rows = (await db.execute(stmt)).scalars().all()
    return [ShopInventoryMovementOut.model_validate(r) for r in rows]
