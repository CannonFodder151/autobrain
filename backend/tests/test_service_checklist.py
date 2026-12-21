"""Service checklist templates + persisted steps_done (AUT-400 Phase 2).

Requires the compose Postgres (same as the rest of the suite).
"""

import os

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test-user:test-password@postgres:5432/autobrain")
os.environ.setdefault("SECRET_KEY", "test-secret")

import json
import uuid  # noqa: E402
from datetime import date  # noqa: E402

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.core.security import create_access_token, hash_password  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models.service import ServiceRecord  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.vehicle import Vehicle  # noqa: E402
from app.services import odometer as odometer_svc  # noqa: E402
from app.services.service_checklist import (  # noqa: E402
    SCHEDULE_TYPES,
    normalize_steps_done,
    template_steps,
)


async def _owner_and_vehicle() -> tuple[str, str]:
    email = f"owner-{uuid.uuid4().hex[:8]}@example.com"
    async with SessionLocal() as db:
        owner = User(
            email=email,
            display_name="Owner",
            hashed_password=hash_password("hunter22"),
            max_vehicles=3,
        )
        db.add(owner)
        await db.commit()
        await db.refresh(owner)

        vehicle = Vehicle(user_id=owner.id, nickname="R34 Skyline")
        db.add(vehicle)
        await db.commit()
        await db.refresh(vehicle)
        return owner.id, vehicle.id


def _auth_headers(owner_id: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(owner_id)}"}


# --- pure rules ---------------------------------------------------------

def test_template_available_for_all_schedule_types():
    for service_type in SCHEDULE_TYPES:
        steps = template_steps(service_type)
        assert isinstance(steps, list)
        assert len(steps) >= 2
        assert all(isinstance(step, str) and step.strip() for step in steps)
        assert len(set(steps)) == len(steps)


def test_template_fallback_for_unknown_type():
    assert template_steps("nope") == template_steps("scheduled")


def test_normalize_orders_and_dedupes():
    assert normalize_steps_done([2, 0], ["a", "b", "c"]) == [0, 2]


def test_normalize_empty():
    assert normalize_steps_done(None, ["a", "b"]) == []
    assert normalize_steps_done([], ["a", "b"]) == []


def test_normalize_rejects_out_of_range():
    with pytest.raises(ValueError):
        normalize_steps_done([3], ["a", "b"])


def test_normalize_rejects_negative():
    with pytest.raises(ValueError):
        normalize_steps_done([-1], ["a"])


def test_normalize_rejects_duplicate():
    with pytest.raises(ValueError):
        normalize_steps_done([0, 0], ["a", "b"])


def test_normalize_rejects_non_int():
    with pytest.raises(ValueError):
        normalize_steps_done(["0"], ["a", "b"])


def test_normalize_rejects_bool():
    with pytest.raises(ValueError):
        normalize_steps_done([True], ["a", "b"])


# --- API behaviour -------------------------------------------------------

@pytest.mark.asyncio
async def test_create_persists_template_and_steps_done() -> None:
    owner_id, vehicle_id = await _owner_and_vehicle()
    headers = _auth_headers(owner_id)
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        created = await client.post(
            f"/api/v1/vehicles/{vehicle_id}/services",
            json={
                "service_date": "2026-01-10",
                "odometer_km": 12000,
                "service_type": "tyre_rotation",
                "apply_template": True,
                "steps_done": [0, 1],
                "status": "completed",
            },
            headers=headers,
        )
        assert created.status_code == 201, created.text
        body = created.json()
        assert body["steps"] == template_steps("tyre_rotation")
        assert body["steps_done"] == [0, 1]

        fetched = await client.get(
            f"/api/v1/vehicles/{vehicle_id}/services/{body['id']}", headers=headers
        )
        assert fetched.status_code == 200
        assert fetched.json()["steps"] == template_steps("tyre_rotation")
        assert fetched.json()["steps_done"] == [0, 1]


@pytest.mark.asyncio
async def test_create_rejects_out_of_range_steps_done() -> None:
    owner_id, vehicle_id = await _owner_and_vehicle()
    headers = _auth_headers(owner_id)
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            f"/api/v1/vehicles/{vehicle_id}/services",
            json={
                "service_date": "2026-01-10",
                "odometer_km": 12000,
                "service_type": "scheduled",
                "steps": ["a", "b"],
                "steps_done": [5],
            },
            headers=headers,
        )
        assert resp.status_code == 400, resp.text


@pytest.mark.asyncio
async def test_create_rejects_duplicate_steps_done() -> None:
    owner_id, vehicle_id = await _owner_and_vehicle()
    headers = _auth_headers(owner_id)
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            f"/api/v1/vehicles/{vehicle_id}/services",
            json={
                "service_date": "2026-01-10",
                "odometer_km": 12000,
                "service_type": "scheduled",
                "steps": ["a", "b"],
                "steps_done": [0, 0],
            },
            headers=headers,
        )
        assert resp.status_code == 400, resp.text


@pytest.mark.asyncio
async def test_create_rejects_non_int_steps_done() -> None:
    owner_id, vehicle_id = await _owner_and_vehicle()
    headers = _auth_headers(owner_id)
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            f"/api/v1/vehicles/{vehicle_id}/services",
            json={
                "service_date": "2026-01-10",
                "odometer_km": 12000,
                "service_type": "scheduled",
                "steps": ["a", "b"],
                "steps_done": ["x"],
            },
            headers=headers,
        )
        # Non-int is a Pydantic schema-layer rejection (422) before the runtime
        # validator; range/duplicate/negative are business-rule rejections (400).
        # Both are 4xx per the CR-03 requirement.
        assert resp.status_code in (400, 422), resp.text


@pytest.mark.asyncio
async def test_update_steps_done_validation_and_persist() -> None:
    owner_id, vehicle_id = await _owner_and_vehicle()
    headers = _auth_headers(owner_id)
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        created = await client.post(
            f"/api/v1/vehicles/{vehicle_id}/services",
            json={
                "service_date": "2026-01-10",
                "odometer_km": 12000,
                "service_type": "scheduled",
                "steps": ["a", "b", "c"],
            },
            headers=headers,
        )
        assert created.status_code == 201, created.text
        service_id = created.json()["id"]

        bad = await client.patch(
            f"/api/v1/vehicles/{vehicle_id}/services/{service_id}",
            json={"steps_done": [99]},
            headers=headers,
        )
        assert bad.status_code == 400, bad.text

        good = await client.patch(
            f"/api/v1/vehicles/{vehicle_id}/services/{service_id}",
            json={"steps_done": [2, 0]},
            headers=headers,
        )
        assert good.status_code == 200, good.text
        assert good.json()["steps_done"] == [0, 2]


@pytest.mark.asyncio
async def test_backward_compat_null_steps_reads_empty() -> None:
    owner_id, vehicle_id = await _owner_and_vehicle()

    async with SessionLocal() as db:
        legacy = ServiceRecord(
            vehicle_id=vehicle_id,
            service_date=date(2025, 1, 1),
            odometer_km=1000,
            service_type="scheduled",
            steps=None,
        )
        db.add(legacy)
        await db.commit()
        await db.refresh(legacy)
        legacy_id = legacy.id

    headers = _auth_headers(owner_id)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get(
            f"/api/v1/vehicles/{vehicle_id}/services/{legacy_id}", headers=headers
        )
        assert resp.status_code == 200
        assert resp.json()["steps"] == []
        assert resp.json()["steps_done"] == []


@pytest.mark.asyncio
async def test_create_always_stores_empty_steps_as_json_array() -> None:
    owner_id, vehicle_id = await _owner_and_vehicle()
    headers = _auth_headers(owner_id)
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        created = await client.post(
            f"/api/v1/vehicles/{vehicle_id}/services",
            json={
                "service_date": "2026-01-10",
                "odometer_km": 12000,
                "service_type": "scheduled",
                "steps": [],
            },
            headers=headers,
        )
        assert created.status_code == 201, created.text
        service_id = created.json()["id"]

    async with SessionLocal() as db:
        raw = await db.get(ServiceRecord, service_id)
        assert raw.steps == "[]"


@pytest.mark.asyncio
async def test_prediction_prefill_template_steps(monkeypatch) -> None:
    async def fake_predict(payload):
        return {
            "service_type": "battery",
            "next_due_km": 20000,
            "next_due_date": "2027-01-01",
            "reason": "auto-suggested",
        }

    monkeypatch.setattr("app.services.ai_client.predict_service", fake_predict)

    owner_id, vehicle_id = await _owner_and_vehicle()
    async with SessionLocal() as db:
        vehicle = await db.get(Vehicle, vehicle_id)
        vehicle.auto_suggest_service = True
        await db.commit()
        await odometer_svc.sync_odometer(db, vehicle, 8000)
        await db.commit()

    async with SessionLocal() as db:
        scheduled = await db.scalar(
            select(ServiceRecord).where(
                ServiceRecord.vehicle_id == vehicle_id,
                ServiceRecord.status == "scheduled",
            )
        )
        assert scheduled is not None
        assert scheduled.steps == json.dumps(template_steps("battery"))
        assert scheduled.steps_done == []
