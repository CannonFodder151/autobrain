"""AUT-995 workshop management: technician assignment on service records.

Covers the API surface for assigning a technician (Engineer) to a scheduled or
completed service: create with technician, read it back, and re-assign on update.
Requires the compose Postgres (same as the rest of the suite).
"""

import os

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test-user:test-password@postgres:5432/autobrain")
os.environ.setdefault("SECRET_KEY", "test-secret")

import uuid  # noqa: E402

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.core.security import create_access_token, hash_password  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models.engineer import Engineer  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.vehicle import Vehicle  # noqa: E402


async def _setup(suffix: str) -> tuple[str, str, str]:
    async with SessionLocal() as db:
        owner = User(
            email=f"owner-{suffix}@example.com",
            display_name="Owner",
            hashed_password=hash_password("hunter22"),
            max_vehicles=3,
        )
        db.add(owner)
        await db.commit()
        await db.refresh(owner)

        engineer = Engineer(
            display_name="Sam Mechanic",
            email=f"sam-{suffix}@example.com",
            specialties=["brakes", "oil"],
        )
        db.add(engineer)
        await db.commit()
        await db.refresh(engineer)

        vehicle = Vehicle(user_id=owner.id, nickname="R34 Skyline")
        db.add(vehicle)
        await db.commit()
        await db.refresh(vehicle)
        return create_access_token(owner.id), vehicle.id, engineer.id


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_technician_assignment_create_read_update() -> None:
    token, vehicle_id, engineer_id = await _setup(uuid.uuid4().hex[:8])
    transport = ASGITransport(app=app)
    headers = _headers(token)

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        created = await client.post(
            f"/api/v1/vehicles/{vehicle_id}/services",
            json={
                "service_date": "2026-01-10",
                "odometer_km": 12000,
                "service_type": "scheduled",
                "workshop": "AutoBrain AutoWorks",
                "technician_id": engineer_id,
                "technician_name": "Sam Mechanic",
                "cost": 80.0,
                "status": "completed",
                "items": [],
            },
            headers=headers,
        )
        assert created.status_code == 201, created.text
        body = created.json()
        assert body["technician_id"] == engineer_id
        assert body["technician_name"] == "Sam Mechanic"
        service_id = body["id"]

        fetched = await client.get(
            f"/api/v1/vehicles/{vehicle_id}/services/{service_id}", headers=headers
        )
        assert fetched.status_code == 200, fetched.text
        assert fetched.json()["technician_id"] == engineer_id
        assert fetched.json()["technician_name"] == "Sam Mechanic"

        updated = await client.patch(
            f"/api/v1/vehicles/{vehicle_id}/services/{service_id}",
            json={"technician_name": "Sam Updated", "status": "completed"},
            headers=headers,
        )
        assert updated.status_code == 200, updated.text
        assert updated.json()["technician_id"] == engineer_id
        assert updated.json()["technician_name"] == "Sam Updated"
