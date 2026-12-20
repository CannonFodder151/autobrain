"""AUT-1563: unified ingestion APIs — receipt review/correct, CSV import, duplicate hints."""

import os

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:////tmp/autobrain-test.db")
os.environ.setdefault("SECRET_KEY", "test-secret")

import json  # noqa: E402
import uuid  # noqa: E402

import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import func, select  # noqa: E402

from app.core.security import create_access_token, hash_password  # noqa: E402
from app.db.session import SessionLocal, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.fuel import FuelLog  # noqa: E402
from app.models.part import Part  # noqa: E402
from app.models.receipt import ExtractedItem, Receipt  # noqa: E402
from app.models.service import ServiceItem, ServiceRecord  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.vehicle import Vehicle, VehicleEvent  # noqa: E402

@pytest_asyncio.fixture(scope="module", autouse=True, loop_scope="session")
async def _init_schema() -> None:
    await init_db()

async def _world() -> dict:
    suffix = uuid.uuid4().hex[:8]
    async with SessionLocal() as db:
        owner = User(
            email=f"ing-{suffix}@example.com",
            display_name="Owner",
            hashed_password=hash_password("hunter22"),
            max_vehicles=3,
        )
        other = User(
            email=f"other-{suffix}@example.com",
            display_name="Other",
            hashed_password=hash_password("hunter22"),
            max_vehicles=3,
        )
        db.add_all([owner, other])
        await db.commit()
        await db.refresh(owner)
        await db.refresh(other)
        vehicle = Vehicle(user_id=owner.id, nickname="Ing Whip", rego="ING123")
        db.add(vehicle)
        await db.commit()
        await db.refresh(vehicle)
        token = create_access_token(owner.id)
        other_token = create_access_token(other.id)
        vehicle_id = vehicle.id
        owner_id = owner.id
    client = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    return {
        "client": client,
        "headers": {"Authorization": f"Bearer {token}"},
        "other_headers": {"Authorization": f"Bearer {other_token}"},
        "vehicle_id": vehicle_id,
        "owner_id": owner_id,
    }

async def _make_receipt(
    world: dict, *, status: str = "done", total: float | None = 120.5, items: bool = True
) -> str:
    async with SessionLocal() as db:
        receipt = Receipt(
            vehicle_id=world["vehicle_id"],
            file_key=f"receipts/{world['vehicle_id']}/r.jpg",
            original_name="invoice.jpg",
            content_type="image/jpeg",
            ocr_status=status,
            vendor="OCR Vendor",
            total=total,
            tax=10.0,
            currency="AUD",
            invoice_date="2026-02-01",
            extracted=json.dumps({"vendor": "OCR Vendor", "total": total, "items": []}),
        )
        db.add(receipt)
        await db.flush()
        if items:
            db.add_all([
                ExtractedItem(
                    receipt_id=receipt.id, kind="part", name="Oil Filter",
                    quantity=2, unit_cost=15.0, warranty_months=12,
                ),
                ExtractedItem(
                    receipt_id=receipt.id, kind="labour", name="Labour",
                    quantity=1, unit_cost=80.0,
                ),
            ])
        await db.commit()
        return receipt.id

@pytest.mark.asyncio
async def test_receipt_get_patch_and_apply_to_service() -> None:
    w = await _world()
    c = w["client"]
    vid = w["vehicle_id"]
    h = w["headers"]
    rid = await _make_receipt(w)
    try:
        # Wrong vehicle / wrong owner rejected.
        r = await c.get(f"/api/v1/vehicles/wrong/receipts/{rid}", headers=h)
        assert r.status_code == 404, r.text
        r = await c.get(f"/api/v1/vehicles/{vid}/receipts/{rid}", headers=w["other_headers"])
        assert r.status_code == 404, r.text

        r = await c.get(f"/api/v1/vehicles/{vid}/receipts/{rid}", headers=h)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["vendor"] == "OCR Vendor"
        assert len(body["items"]) == 2
        assert {i["name"] for i in body["items"]} == {"Oil Filter", "Labour"}
        original_extracted = body["extracted"]

        # PATCH corrects fields + replaces items, preserving raw extraction.
        r = await c.patch(
            f"/api/v1/vehicles/{vid}/receipts/{rid}",
            headers=h,
            json={
                "vendor": "Corrected Vendor",
                "total": 99.0,
                "tax": 9.0,
                "currency": "nzd",
                "invoice_date": "2026-02-03",
                "items": [
                    {
                        "kind": "part", "name": "Brake Pads",
                        "quantity": 1, "unit_cost": 70.0, "warranty_months": 24,
                    },
                    {"kind": "labour", "name": "Fitting", "quantity": 1, "unit_cost": 29.0},
                ],
            },
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["vendor"] == "Corrected Vendor"
        assert body["total"] == 99.0
        assert body["currency"] == "NZD"
        assert body["invoice_date"] == "2026-02-03"
        assert body["extracted"] == original_extracted
        assert {i["name"] for i in body["items"]} == {"Brake Pads", "Fitting"}

        r = await c.patch(
            f"/api/v1/vehicles/{vid}/receipts/{rid}", headers=h,
            json={"items": [{"name": "x", "quantity": 0}]},
        )
        assert r.status_code == 422, r.text

        # Pending receipts cannot be patched.
        pending = await _make_receipt(w, status="pending", items=False)
        r = await c.patch(
            f"/api/v1/vehicles/{vid}/receipts/{pending}",
            headers=h, json={"vendor": "x"},
        )
        assert r.status_code == 409, r.text

        # Apply to service uses supplied date/odometer/description/cost.
        r = await c.post(
            f"/api/v1/vehicles/{vid}/receipts/{rid}/apply-to-service",
            headers=h,
            json={
                "service_date": "2026-02-05",
                "odometer_km": 12345,
                "service_type": "scheduled",
                "workshop": "My Workshop",
                "description": "Brake job",
                "cost": 95.0,
                "notes": "from invoice",
                "add_parts_to_inventory": True,
            },
        )
        assert r.status_code == 200, r.text

        async with SessionLocal() as db:
            svc = await db.scalar(
                select(ServiceRecord).where(ServiceRecord.vehicle_id == vid)
            )
            assert svc is not None
            assert svc.service_date.isoformat() == "2026-02-05"
            assert svc.odometer_km == 12345
            assert svc.workshop == "My Workshop"
            assert svc.description == "Brake job"
            assert svc.cost == 95.0
            assert svc.status == "completed"
            items = list((
                await db.scalars(select(ServiceItem).where(ServiceItem.service_id == svc.id))
            ).all())
            assert {i.name for i in items} == {"Brake Pads", "Fitting"}
            part = await db.scalar(
                select(Part).where(Part.vehicle_id == vid, Part.name == "Brake Pads")
            )
            assert part is not None and part.quantity == 1
            event = await db.scalar(
                select(VehicleEvent).where(VehicleEvent.source_id == svc.id)
            )
            assert event is not None
            applied = list((
                await db.scalars(
                    select(ExtractedItem).where(ExtractedItem.receipt_id == rid)
                )
            ).all())
            assert all(i.applied_to_service for i in applied)
    finally:
        await c.aclose()

@pytest.mark.asyncio
async def test_apply_receipt_to_fuel() -> None:
    w = await _world()
    c = w["client"]
    vid = w["vehicle_id"]
    h = w["headers"]
    rid = await _make_receipt(w, total=90.0, items=False)
    try:
        r = await c.post(
            f"/api/v1/vehicles/{vid}/receipts/{rid}/apply-to-fuel",
            headers=h,
            json={
                "date": "2026-02-10",
                "odometer_km": 15500,
                "litres": 40.0,
                "price_per_litre": 2.25,
                "station": "BP",
                "fuel_type": "U91",
            },
        )
        assert r.status_code == 201, r.text
        log = r.json()
        assert log["fill_date"] == "2026-02-10"
        assert log["total_cost"] == 90.0
        assert log["price_per_litre"] == 2.25
        assert log["receipt_id"] == rid
        assert "BP" in (log["notes"] or "") and "U91" in (log["notes"] or "")

        # Second apply for same receipt is rejected.
        r = await c.post(
            f"/api/v1/vehicles/{vid}/receipts/{rid}/apply-to-fuel",
            headers=h,
            json={"odometer_km": 15600, "litres": 40.0, "price_per_litre": 2.2},
        )
        assert r.status_code == 409, r.text

        # Missing price/total on receipt -> 422.
        rid2 = await _make_receipt(w, total=None, items=False)
        r = await c.post(
            f"/api/v1/vehicles/{vid}/receipts/{rid2}/apply-to-fuel",
            headers=h,
            json={"odometer_km": 15600, "litres": 40.0},
        )
        assert r.status_code == 422, r.text

        async with SessionLocal() as db:
            event = await db.scalar(
                select(VehicleEvent).where(VehicleEvent.source_id == log["id"])
            )
            assert event is not None and event.event_type == "fuel"
    finally:
        await c.aclose()

@pytest.mark.asyncio
async def test_duplicate_hints_endpoint() -> None:
    w = await _world()
    c = w["client"]
    vid = w["vehicle_id"]
    h = w["headers"]
    try:
        r = await c.post(
            f"/api/v1/vehicles/{vid}/services",
            headers=h,
            json={
                "service_date": "2026-03-01", "odometer_km": 20000,
                "service_type": "scheduled", "cost": 200.0, "status": "completed",
            },
        )
        assert r.status_code == 201, r.text
        svc_id = r.json()["id"]
        r = await c.post(
            f"/api/v1/vehicles/{vid}/fuel",
            headers=h,
            json={
                "fill_date": "2026-03-02", "odometer_km": 20100,
                "litres": 40.0, "price_per_litre": 2.0,
            },
        )
        assert r.status_code == 201, r.text
        fuel_id = r.json()["id"]

        r = await c.get(
            f"/api/v1/vehicles/{vid}/ingestion/duplicates",
            headers=h,
            params={"kind": "service", "date": "2026-03-02", "total": 205.0, "odometer_km": 20050},
        )
        assert r.status_code == 200, r.text
        cands = r.json()["candidates"]
        assert any(x["id"] == svc_id for x in cands)
        assert set(cands[0]) == {"id", "date", "summary", "cost", "odometer_km"}

        r = await c.get(
            f"/api/v1/vehicles/{vid}/ingestion/duplicates",
            headers=h,
            params={"kind": "fuel", "date": "2026-03-01", "total": 80.0, "odometer_km": 20120},
        )
        assert r.status_code == 200, r.text
        assert any(x["id"] == fuel_id for x in r.json()["candidates"])

        r = await c.get(
            f"/api/v1/vehicles/{vid}/ingestion/duplicates",
            headers=h,
            params={"kind": "bogus", "date": "2026-03-01"},
        )
        assert r.status_code == 422, r.text
    finally:
        await c.aclose()

@pytest.mark.asyncio
async def test_csv_preview_and_commit_service() -> None:
    w = await _world()
    c = w["client"]
    vid = w["vehicle_id"]
    h = w["headers"]
    try:
        existing = await c.post(
            f"/api/v1/vehicles/{vid}/services",
            headers=h,
            json={
                "service_date": "2026-04-10", "odometer_km": 30000,
                "service_type": "scheduled", "cost": 300.0, "status": "completed",
            },
        )
        assert existing.status_code == 201, existing.text
        existing_id = existing.json()["id"]

        csv_text = (
            "service_date,odometer_km,service_type,description,workshop,cost,currency,notes\n"
            "2026-04-11,30010,scheduled,Duplicate oil,Shop A,305.00,AUD,\n"
            "2026-04-20,31000,scheduled,New brakes,Shop B,420.50,AUD,front pads\n"
            "not-a-date,32000,scheduled,Bad date,Shop C,10,AUD,\n"
            "2026-04-25,abc,scheduled,Bad odo,Shop C,10,AUD,\n"
        )

        r = await c.post(
            f"/api/v1/vehicles/{vid}/import/service/preview",
            headers=h,
            files={"file": ("services.csv", csv_text.encode(), "text/csv")},
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["total_rows"] == 4
        assert body["valid_rows"] == 2
        rows = body["rows"]
        assert rows[0]["duplicate_hints"] and rows[0]["duplicate_hints"][0]["id"] == existing_id
        assert rows[1]["valid"] and not rows[1]["duplicate_hints"]
        assert rows[2]["errors"] and rows[3]["errors"]
        # Preview makes no writes.
        async with SessionLocal() as db:
            count = await db.scalar(
                select(func.count()).select_from(ServiceRecord).where(ServiceRecord.vehicle_id == vid)
            )
            assert count == 1

        r = await c.post(
            f"/api/v1/vehicles/{vid}/import/service/commit",
            headers=h,
            files={"file": ("services.csv", csv_text.encode(), "text/csv")},
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["created_count"] == 1
        assert body["skipped_count"] == 3
        assert len(body["created_ids"]) == 1
        assert any("duplicate" in e["message"].lower() for e in body["errors"])
        assert any("service_date" in e["message"] for e in body["errors"])
        new_id = body["created_ids"][0]
        async with SessionLocal() as db:
            svc = await db.get(ServiceRecord, new_id)
            assert svc is not None
            assert svc.odometer_km == 31000
            assert svc.cost == 420.5
            assert svc.description == "New brakes"
            assert svc.status == "completed"
            event = await db.scalar(
                select(VehicleEvent).where(VehicleEvent.source_id == new_id)
            )
            assert event is not None
    finally:
        await c.aclose()

@pytest.mark.asyncio
async def test_csv_commit_fuel_and_json_rows() -> None:
    w = await _world()
    c = w["client"]
    vid = w["vehicle_id"]
    h = w["headers"]
    try:
        csv_text = (
            "fill_date,odometer_km,litres,price_per_litre,total_cost,is_full_tank,notes\n"
            "2026-05-01,40000,40,2.00,80,true,first\n"
            "2026-05-20,40500,42,2.10,,true,second\n"
            "2026-05-21,40600,-5,2.10,10,true,bad litres\n"
        )
        r = await c.post(
            f"/api/v1/vehicles/{vid}/import/fuel/preview",
            headers=h,
            files={"file": ("fuel.csv", csv_text.encode(), "text/csv")},
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["valid_rows"] == 2
        assert body["rows"][1]["data"]["total_cost"] == 88.2
        assert any("litres" in e for e in body["rows"][2]["errors"])

        r = await c.post(
            f"/api/v1/vehicles/{vid}/import/fuel/commit",
            headers=h,
            files={"file": ("fuel.csv", csv_text.encode(), "text/csv")},
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["created_count"] == 2
        assert body["skipped_count"] == 1
        async with SessionLocal() as db:
            logs = list((
                await db.scalars(
                    select(FuelLog).where(FuelLog.vehicle_id == vid).order_by(FuelLog.fill_date)
                )
            ).all())
            assert len(logs) == 2
            assert logs[1].l_per_100km == pytest.approx(8.4, abs=0.01)
            assert sum(1 for e in await db.scalars(
                select(VehicleEvent).where(VehicleEvent.vehicle_id == vid)
            )) == 2

        # JSON rows commit accepts validated/preview-style rows
        r = await c.post(
            f"/api/v1/vehicles/{vid}/import/service/commit",
            headers=h,
            json={
                "rows": [
                    {
                        "service_date": "2026-06-01", "odometer_km": 50000,
                        "service_type": "scheduled", "cost": 150,
                    },
                    {"service_date": "bad", "odometer_km": 1},
                ]
            },
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["created_count"] == 1
        assert body["skipped_count"] == 1

        r = await c.get(f"/api/v1/vehicles/{vid}/import/service/template", headers=h)
        assert r.status_code == 200, r.text
        tpl = r.json()
        assert "service_date" in tpl["columns"]
        assert "service_date" in tpl["required_columns"]

        # Structural CSV errors
        r = await c.post(
            f"/api/v1/vehicles/{vid}/import/fuel/preview",
            headers=h,
            files={"file": ("bad.csv", b"foo,bar\n1,2\n", "text/csv")},
        )
        assert r.status_code == 422, r.text
        # Wrong owner
        r = await c.get(
            f"/api/v1/vehicles/{vid}/import/service/template",
            headers=w["other_headers"],
        )
        assert r.status_code == 404, r.text
    finally:
        await c.aclose()
