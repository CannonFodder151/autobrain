"""AUT-1662: service export improvements (CSV/PDF/ZIP + manifest + telemetry)."""

import io
import json
import zipfile
from datetime import date, datetime, timezone

import pytest
from pypdf import PdfReader

from app.api.v1 import services
from app.services.export import (
    SERVICE_EXPORT_SCHEMA_VERSION,
    export_service_history_csv,
    export_service_history_pdf,
    export_zip,
)

OLD_CSV_COLUMNS = [
    "Date", "Odometer (km)", "Type", "Workshop", "Cost", "Currency", "Items", "Notes", "Images",
]


class Item:
    def __init__(self):
        self.name = "Oil filter"
        self.quantity = 2
        self.unit_cost = 15.5
        self.kind = "part"
        self.part_no = "OF-123"


class Record:
    def __init__(self):
        self.id = "svc-0001"
        self.status = "completed"
        self.service_date = date(2026, 1, 10)
        self.completed_date = date(2026, 1, 11)
        self.created_at = datetime(2026, 1, 10, 9, 30, tzinfo=timezone.utc)
        self.odometer_km = 12000
        self.service_type = "scheduled"
        self.workshop = "Northside Motors"
        self.cost = 120.0
        self.currency = "AUD"
        self.items = [Item()]
        self.notes = "Replaced filter"
        self.photo_keys = ["receipts/scan1.jpg"]
        self.ai_prediction = "High confidence: logbook interval"
        self.next_due_km = 20000
        self.next_due_date = date(2026, 7, 10)


class Vehicle:
    id = "veh-0001"
    make = "Toyota"
    model = "Corolla"
    nickname = "Test Car"
    rego = "ABC123"


def test_csv_keeps_old_columns_and_appends_new_fields():
    import csv

    generated = "2026-12-20T00:00:00Z"
    raw = export_service_history_csv([Record()], "Toyota Corolla", generated_at=generated)
    rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))

    assert rows[0] == ["AutoBrain Service History", "Toyota Corolla"]
    assert "Generated At" in rows[1] and generated in rows[1]
    assert "Schema Version" in rows[1] and SERVICE_EXPORT_SCHEMA_VERSION in rows[1]
    assert rows[2][:len(OLD_CSV_COLUMNS)] == OLD_CSV_COLUMNS
    for col in [
        "ID", "Status", "Completed Date", "Created At", "Next Due (km)",
        "Next Due Date", "AI Prediction", "Item Breakdown",
    ]:
        assert col in rows[2]

    assert len(rows) == 4
    row = dict(zip(rows[2], rows[3]))
    assert row["ID"] == "svc-0001"
    assert row["Status"] == "completed"
    assert row["Completed Date"] == "2026-01-11"
    assert row["Created At"] == "2026-01-10T09:30:00Z"
    assert row["Next Due (km)"] == "20000"
    assert row["Next Due Date"] == "2026-07-10"
    assert row["AI Prediction"] == "High confidence: logbook interval"
    assert "Oil filter" in row["Item Breakdown"]
    assert "qty=2" in row["Item Breakdown"]
    assert "unit_cost=15.5" in row["Item Breakdown"]
    assert "kind=part" in row["Item Breakdown"]
    assert "part_no=OF-123" in row["Item Breakdown"]


def test_pdf_includes_record_fields_and_metadata():
    generated = "2026-12-20T00:00:00Z"
    pdf = export_service_history_pdf(
        [Record()], "Toyota Corolla", generated_at=generated,
    )
    assert pdf[:4] == b"%PDF"
    text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(pdf)).pages)
    for expected in [
        "svc-0001", "completed", "2026-01-11", "2026-01-10T09:30:00Z",
        "20000 km", "2026-07-10", "High confidence: logbook interval",
        "Oil filter", "part_no=OF-123", "qty=2", "unit_cost=15.5",
        "kind=part", "Northside Motors", "Replaced filter",
        generated, SERVICE_EXPORT_SCHEMA_VERSION,
    ]:
        assert expected in text, expected


def test_zip_manifest_and_image_mapping_preserved():
    raw_csv = export_service_history_csv([Record()], "Toyota Corolla", generated_at="2026-12-20T00:00:00Z")
    manifest = {
        "schema_version": SERVICE_EXPORT_SCHEMA_VERSION,
        "generated_at": "2026-12-20T00:00:00Z",
        "vehicle_label": "Toyota Corolla",
        "format": "zip",
        "record_count": 1,
    }
    zipped = export_zip(raw_csv, {"scan1.jpg": b"jpegdata"}, manifest=manifest)
    with zipfile.ZipFile(io.BytesIO(zipped)) as zf:
        names = set(zf.namelist())
        assert {"export.csv", "images/scan1.jpg", "manifest.json"} <= names
        assert zf.read("images/scan1.jpg") == b"jpegdata"
        meta = json.loads(zf.read("manifest.json"))
        assert meta["schema_version"] == SERVICE_EXPORT_SCHEMA_VERSION
        assert meta["generated_at"] == "2026-12-20T00:00:00Z"
        assert meta["vehicle_label"] == "Toyota Corolla"
        assert meta["format"] == "zip"
        assert meta["record_count"] == 1
        paths = {f["path"]: f for f in meta["files"]}
        assert paths["export.csv"]["bytes"] == len(raw_csv)
        assert paths["images/scan1.jpg"]["bytes"] == len(b"jpegdata")
        assert all(f["modified_at"] == "2026-12-20T00:00:00Z" for f in meta["files"])
        inner_csv = zf.read("export.csv").decode("utf-8-sig")
        assert "Generated At" in inner_csv and "Schema Version" in inner_csv


class FakeLogger:
    def __init__(self):
        self.events = []

    def info(self, event, **kwargs):
        self.events.append((event, kwargs))


@pytest.mark.asyncio
async def test_export_route_emits_telemetry_and_zip_manifest(monkeypatch):
    fake_logger = FakeLogger()
    monkeypatch.setattr(services, "logger", fake_logger)

    async def fake_vehicle(*_args, **_kwargs):
        return Vehicle()

    async def fake_records(*_args, **_kwargs):
        return [Record()]

    async def fake_get_object(key):
        assert key == "receipts/scan1.jpg"
        return b"jpegdata"

    monkeypatch.setattr(services, "get_accessible_vehicle", fake_vehicle)
    monkeypatch.setattr(services, "list_completed_services", fake_records)
    monkeypatch.setattr(services, "get_object", fake_get_object)

    resp = await services.export("veh-0001", fmt="zip", db=None, user=None)
    assert resp.status_code == 200
    assert resp.media_type == "application/zip"
    with zipfile.ZipFile(io.BytesIO(resp.body)) as zf:
        assert "manifest.json" in zf.namelist()
        assert "images/scan1.jpg" in zf.namelist()
        meta = json.loads(zf.read("manifest.json"))
        assert meta["vehicle_label"] == "Toyota Corolla"
        assert meta["schema_version"] == SERVICE_EXPORT_SCHEMA_VERSION
        assert meta["generated_at"].endswith("Z")
        assert "ABC123" not in json.dumps(meta)

    event, fields = fake_logger.events[-1]
    assert event == "service_history_exported"
    assert fields == {"format": "zip", "record_count": 1, "vehicle_id": "veh-0001"}
    assert "ABC123" not in json.dumps(fields)


def test_pdf_escapes_xml_special_chars_in_detail_text():
    class SpecialItem(Item):
        def __init__(self):
            super().__init__()
            self.name = "Oil & filter <premium>"

    class SpecialRecord(Record):
        def __init__(self):
            super().__init__()
            self.items = [SpecialItem()]
            self.ai_prediction = "Replace A & B <now>"

    pdf = export_service_history_pdf([SpecialRecord()], "Toyota Corolla")
    assert pdf[:4] == b"%PDF"
    text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(pdf)).pages)
    assert "Oil & filter <premium>" in text
    assert "Replace A & B <now>" in text
