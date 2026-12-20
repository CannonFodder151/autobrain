"""Receipt & parts scanner routes (OCR + AI extraction)."""

from datetime import date

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_write
from app.services.events import add_event
from app.services.ownership import get_accessible_vehicle
from app.services.rate_limit import require_ai_rate_limit
from app.core.logging import get_logger
from app.core.storage import delete_object, detect_mime, ensure_bucket, upload_object
from app.db.session import get_db
from app.models.fuel import FuelLog
from app.models.part import Part, PartMovement
from app.models.receipt import ExtractedItem, Receipt
from app.models.service import ServiceItem, ServiceRecord
from app.models.user import User
from app.schemas.fuel import FuelLogOut
from app.schemas.receipt import (
    ApplyToFuelRequest,
    ApplyToServiceRequest,
    ExtractedItemOut,
    ReceiptDetailOut,
    ReceiptOut,
    ReceiptUpdate,
)
from app.services import fuel as fuel_svc
from app.services.odometer import sync_odometer
from app.services.service_records import ensure_completed_event, resolve_linked_diagnostics
from app.workers.tasks import fire_and_forget, process_receipt, queue_embedding

logger = get_logger(__name__)
router = APIRouter(prefix="/vehicles/{vehicle_id}/receipts", tags=["receipts"])

ALLOWED_TYPES = {"application/pdf", "image/jpeg", "image/png", "image/webp", "image/heic", "image/tiff"}
ALLOWED_EXTS = {"pdf", "jpg", "jpeg", "png", "webp", "heic", "heif", "tiff", "tif"}
MAX_BYTES = 15 * 1024 * 1024


def _ext(filename: str | None) -> str:
    if not filename or "." not in filename:
        return "bin"
    return filename.rsplit(".", 1)[-1].lower()


@router.post("", response_model=ReceiptOut, status_code=201)
async def upload_receipt(
    vehicle_id: str,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
    _: User = Depends(require_ai_rate_limit),
) -> Receipt:
    """Upload a receipt for AI OCR + parts extraction."""
    await get_accessible_vehicle(db, vehicle_id, user)
    data = await file.read()
    if len(data) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="File too large (max 15MB)")
    content_type = detect_mime(file.filename, file.content_type, data)
    if content_type not in ALLOWED_TYPES:
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported file type: {file.filename or file.content_type}. "
            "Supported: PDF, JPG, PNG, WEBP, HEIC.",
        )
    await ensure_bucket()
    key = f"receipts/{vehicle_id}/{Receipt.__tablename__}_upload_{_rand()}.{_ext(file.filename)}"
    await upload_object(key, data, content_type)
    receipt = Receipt(
        vehicle_id=vehicle_id,
        file_key=key,
        original_name=file.filename,
        content_type=content_type,
        ocr_status="pending",
    )
    db.add(receipt)
    await db.commit()
    await db.refresh(receipt)
    fire_and_forget(process_receipt, receipt.id)
    return receipt

@router.get("", response_model=list[ReceiptOut])
async def list_receipts(
    vehicle_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[Receipt]:
    await get_accessible_vehicle(db, vehicle_id, user)
    rows = await db.scalars(
        select(Receipt).where(Receipt.vehicle_id == vehicle_id).order_by(Receipt.created_at.desc())
    )
    return list(rows)


@router.get("/{receipt_id}", response_model=ReceiptDetailOut)
async def get_receipt(
    vehicle_id: str,
    receipt_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ReceiptDetailOut:
    await get_accessible_vehicle(db, vehicle_id, user)
    receipt = await db.get(Receipt, receipt_id)
    if not receipt or receipt.vehicle_id != vehicle_id:
        raise HTTPException(status_code=404, detail="Receipt not found")
    return await _receipt_detail(db, receipt)

@router.patch("/{receipt_id}", response_model=ReceiptDetailOut)
async def update_receipt(
    vehicle_id: str,
    receipt_id: str,
    payload: ReceiptUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> ReceiptDetailOut:
    """Persist user corrections to OCR fields/items; original `extracted` JSON is untouched."""
    await get_accessible_vehicle(db, vehicle_id, user)
    receipt = await db.get(Receipt, receipt_id)
    if not receipt or receipt.vehicle_id != vehicle_id:
        raise HTTPException(status_code=404, detail="Receipt not found")
    if receipt.ocr_status not in ("done", "failed"):
        raise HTTPException(
            status_code=409,
            detail="Receipt is still being processed — try again once extraction finishes",
        )
    updates = payload.model_dump(exclude_unset=True)
    items = updates.pop("items", None)
    if "currency" in updates:
        cur = updates["currency"]
        updates["currency"] = (cur or "AUD").strip().upper() or "AUD"
    if "invoice_date" in updates and updates["invoice_date"] is not None:
        updates["invoice_date"] = updates["invoice_date"].strip() or None
    if "vendor" in updates and updates["vendor"] is not None:
        updates["vendor"] = updates["vendor"].strip() or None
    for key, value in updates.items():
        setattr(receipt, key, value)
    if items is not None:
        await db.execute(delete(ExtractedItem).where(ExtractedItem.receipt_id == receipt_id))
        await db.flush()
        for item in items:
            db.add(ExtractedItem(receipt_id=receipt_id, **item))
    await db.commit()
    await db.refresh(receipt)
    return await _receipt_detail(db, receipt)

async def _receipt_detail(db: AsyncSession, receipt: Receipt) -> ReceiptDetailOut:
    rows = list((await db.scalars(
        select(ExtractedItem)
        .where(ExtractedItem.receipt_id == receipt.id)
        .order_by(ExtractedItem.created_at, ExtractedItem.id)
    )).all())
    base = ReceiptOut.model_validate(receipt).model_dump()
    return ReceiptDetailOut(
        **base,
        items=[ExtractedItemOut.model_validate(r) for r in rows],
    )

@router.delete("/{receipt_id}", status_code=204)
async def delete_receipt(
    vehicle_id: str,
    receipt_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> None:
    """Delete a scanned receipt (e.g. one stuck on 'pending' after OCR failed)."""
    await get_accessible_vehicle(db, vehicle_id, user)
    receipt = await db.get(Receipt, receipt_id)
    if not receipt or receipt.vehicle_id != vehicle_id:
        raise HTTPException(status_code=404, detail="Receipt not found")
    from app.models.fuel import FuelLog

    linked = await db.scalar(select(FuelLog).where(FuelLog.receipt_id == receipt_id))
    if linked:
        raise HTTPException(
            status_code=409,
            detail="Receipt is attached to a fuel record — remove it from the fuel log first",
        )
    await db.execute(delete(ExtractedItem).where(ExtractedItem.receipt_id == receipt_id))
    file_key = receipt.file_key
    await db.delete(receipt)
    await db.commit()
    try:
        await delete_object(file_key)
    except Exception:
        pass


@router.post("/{receipt_id}/apply-to-service", response_model=ReceiptOut)
async def apply_receipt_to_service(
    vehicle_id: str,
    receipt_id: str,
    payload: ApplyToServiceRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> Receipt:
    await get_accessible_vehicle(db, vehicle_id, user)
    receipt = await db.get(Receipt, receipt_id)
    if not receipt or receipt.vehicle_id != vehicle_id:
        raise HTTPException(status_code=404, detail="Receipt not found")
    if receipt.ocr_status not in ("done", "failed"):
        raise HTTPException(status_code=409, detail="Receipt not extracted yet")

    service_date = payload.service_date or _today()
    service = ServiceRecord(
        vehicle_id=vehicle_id,
        service_date=service_date,
        odometer_km=payload.odometer_km,
        service_type=payload.service_type,
        description=payload.description,
        workshop=payload.workshop or receipt.vendor,
        cost=payload.cost if payload.cost is not None else (receipt.total or 0.0),
        currency=payload.currency or receipt.currency or "AUD",
        notes=payload.notes or f"From scanned receipt {receipt.original_name or receipt_id}",
        status="completed",
        completed_date=service_date,
        photo_keys=[receipt.file_key],
    )
    db.add(service)
    await db.flush()

    items = list((await db.scalars(
        select(ExtractedItem).where(ExtractedItem.receipt_id == receipt_id)
    )).all())
    for item in items:
        si = ServiceItem(
            service_id=service.id,
            name=item.name,
            quantity=item.quantity,
            unit_cost=item.unit_cost,
            kind=item.kind,
        )
        db.add(si)
        if item.kind == "part" and payload.add_parts_to_inventory:
            part = await db.scalar(
                select(Part).where(
                    Part.vehicle_id == vehicle_id,
                    Part.sku == item.name.lower().replace(" ", "-"),
                )
            )
            if part:
                part.quantity += item.quantity
            else:
                part = Part(
                    vehicle_id=vehicle_id,
                    name=item.name,
                    sku=item.name.lower().replace(" ", "-"),
                    quantity=item.quantity,
                    unit_cost=item.unit_cost,
                    warranty_months=item.warranty_months,
                )
                db.add(part)
                await db.flush()
            db.add(PartMovement(part_id=part.id, delta=item.quantity, reason="scan", service_id=service.id))
        item.applied_to_service = True
    await db.flush()
    await ensure_completed_event(db, service)
    await resolve_linked_diagnostics(db, service)
    await db.commit()
    await db.refresh(receipt)
    queue_embedding("service", str(service.id))
    queue_embedding("receipt", receipt_id)
    return receipt

@router.post("/{receipt_id}/apply-to-fuel", response_model=FuelLogOut, status_code=201)
async def apply_receipt_to_fuel(
    vehicle_id: str,
    receipt_id: str,
    payload: ApplyToFuelRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> FuelLog:
    """Create a fuel log from a (possibly corrected) receipt."""
    vehicle = await get_accessible_vehicle(db, vehicle_id, user)
    receipt = await db.get(Receipt, receipt_id)
    if not receipt or receipt.vehicle_id != vehicle_id:
        raise HTTPException(status_code=404, detail="Receipt not found")
    if receipt.ocr_status not in ("done", "failed"):
        raise HTTPException(status_code=409, detail="Receipt not extracted yet")
    existing = await db.scalar(select(FuelLog).where(FuelLog.receipt_id == receipt_id))
    if existing:
        raise HTTPException(status_code=409, detail="Receipt already applied to a fuel record")

    total = payload.total_cost if payload.total_cost is not None else payload.total
    price = payload.price_per_litre
    if total is None and price is None:
        if receipt.total and receipt.total > 0:
            total = receipt.total
        else:
            raise HTTPException(
                status_code=422,
                detail="Provide price_per_litre or total (receipt has no total)",
            )
    if total is None:
        total = round(payload.litres * price, 2)
    elif price is None:
        price = round(total / payload.litres, 3)

    fill_date = payload.fill_date or payload.date or _today()
    note_parts: list[str] = []
    if payload.notes:
        note_parts.append(payload.notes.strip())
    if payload.station:
        note_parts.append(f"Station: {payload.station.strip()}")
    if payload.fuel_type:
        note_parts.append(f"Fuel: {payload.fuel_type.strip()}")
    notes = "; ".join(p for p in note_parts if p)[:500] or None

    log = FuelLog(
        vehicle_id=vehicle_id,
        fill_date=fill_date,
        odometer_km=payload.odometer_km,
        litres=payload.litres,
        price_per_litre=price,
        total_cost=total,
        is_full_tank=payload.is_full_tank,
        notes=notes,
        receipt_id=receipt_id,
    )
    db.add(log)
    await db.flush()
    await fuel_svc.recompute_efficiency(db, vehicle_id)
    await sync_odometer(db, vehicle, payload.odometer_km, fuel_svc.ref_time(log))
    await add_event(
        db,
        vehicle_id,
        "fuel",
        f"Fuel {payload.litres:.1f}L @ {payload.odometer_km:,} km",
        fill_date,
        payload.odometer_km,
        total,
        log.id,
    )
    await db.commit()
    await db.refresh(log)
    from app.workers.tasks import check_due_notifications
    fire_and_forget(check_due_notifications, vehicle_id)
    return log

def _rand() -> str:
    import uuid
    return str(uuid.uuid4())[:8]


def _today():
    return date.today()

