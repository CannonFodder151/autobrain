"""AUT-1577: diagnostics API tests (AI path, fallback, OBD passthrough, CRUD)."""

import json
import uuid
from datetime import date

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token
from app.db.session import Base, get_db
from app.main import app
from app.models.diagnostic import Diagnostic
from app.models.service import ServiceItem, ServiceRecord
from app.models.user import User
from app.models.vehicle import Vehicle
from app.services.rate_limit import require_ai_rate_limit

engine = create_async_engine(
    "sqlite+aiosqlite://",
    poolclass=StaticPool,
    connect_args={"check_same_thread": False},
)
SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


@pytest_asyncio.fixture(scope="module", autouse=True, loop_scope="session")
async def _schema():
    from app import models as _models  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async def _local_db():
        async with SessionLocal() as session:
            yield session

    app.dependency_overrides[get_db] = _local_db
    app.dependency_overrides[require_ai_rate_limit] = lambda: None
    yield
    app.dependency_overrides.pop(get_db, None)
    app.dependency_overrides.pop(require_ai_rate_limit, None)


async def _make_world(*, role: str = "user", free_account: bool = False) -> dict:
    suffix = uuid.uuid4().hex[:8]
    async with SessionLocal() as db:
        user = User(
            email=f"diag1577-{suffix}@example.com",
            display_name="Diag Tester",
            hashed_password="x",
            role=role,
            max_vehicles=3,
            free_account=free_account,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        vehicle = Vehicle(
            user_id=user.id,
            nickname="Whip",
            make="Toyota",
            model="Corolla",
            year=2018,
            engine="1.8L",
            odometer_km=12345,
            vehicle_type="car",
        )
        db.add(vehicle)
        await db.commit()
        await db.refresh(vehicle)
        user_id, vehicle_id = user.id, vehicle.id
    return {
        "token": create_access_token(user_id),
        "vehicle_id": vehicle_id,
        "base": f"/api/v1/vehicles/{vehicle_id}/diagnostics",
    }


def _client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def _auth(world: dict) -> dict:
    return {"Authorization": f"Bearer {world['token']}"}


def _mock_ai(monkeypatch, result: dict | None) -> list[dict]:
    captured: list[dict] = []

    async def fake_run(payload: dict):
        captured.append(payload)
        return result

    monkeypatch.setattr("app.api.v1.diagnostics.run_diagnostics", fake_run)
    monkeypatch.setattr("app.api.v1.diagnostics.queue_embedding", lambda *a, **k: None)
    return captured


def _ai_result(**overrides) -> dict:
    result = {
        "summary": "Misfire on cylinder 1",
        "severity": "medium",
        "estimated_cost": 250.0,
        "items": [
            {
                "cause": "Cylinder 1 misfire",
                "confidence": 0.9,
                "severity": "high",
                "parts_needed": ["spark plug"],
                "parts": [
                    {"name": "Spark Plug", "part_number": "SP-1"},
                    {"name": "Spark Plug", "part_number": "SP-1"},
                ],
            }
        ],
        "parts_needed": ["spark plug"],
        "recommended_actions": ["replace spark plug"],
        "model": "fake-ai",
    }
    result.update(overrides)
    return result


@pytest.mark.asyncio
async def test_diagnose_ai_path_injects_context_and_persists(monkeypatch) -> None:
    world = await _make_world()
    other = await _make_world()
    captured = _mock_ai(monkeypatch, _ai_result())
    async with _client() as client:
        r = await client.post(
            world["base"],
            headers=_auth(world),
            json={
                "symptoms": "rough idle and shaking",
                "obd_codes": ["p0301", "P0171"],
                "vehicle_context": {"reported_by": "owner"},
            },
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["summary"] == "Misfire on cylinder 1"
        assert body["model"] == "fake-ai"
        assert captured[0]["symptoms"] == "rough idle and shaking"
        assert captured[0]["reported_by"] == "owner"
        assert captured[0]["obd_codes"] == ["p0301", "P0171"]
        assert captured[0]["dtc_details"] == [
            {"code": "P0301", "description": "Cylinder 1 misfire detected"},
            {"code": "P0171", "description": "System too lean (bank 1)"},
        ]
        assert captured[0]["vehicle"] == {
            "make": "Toyota",
            "model": "Corolla",
            "year": 2018,
            "engine": "1.8L",
            "odometer_km": 12345,
            "vehicle_type": "car",
        }

        listed = await client.get(world["base"], headers=_auth(world))
        assert listed.status_code == 200, listed.text
        rows = listed.json()
        assert len(rows) == 1
        assert rows[0]["summary"] == "Misfire on cylinder 1"
        assert rows[0]["status"] == "open"
        assert rows[0]["added_to_service"] is False

        assert (await client.get(world["base"])).status_code == 401
        assert (await client.get(world["base"], headers=_auth(other))).status_code == 404


@pytest.mark.asyncio
async def test_diagnose_fallback_when_ai_unavailable(monkeypatch) -> None:
    world = await _make_world()
    captured = _mock_ai(monkeypatch, None)
    async with _client() as client:
        r = await client.post(
            world["base"],
            headers=_auth(world),
            json={"symptoms": "rough idle", "obd_codes": ["p0301"]},
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["model"] == "rule-based-fallback"
        assert body["summary"]
        assert captured[0]["obd_codes"] == ["p0301"]
        assert captured[0]["dtc_details"][0]["code"] == "P0301"

    async with SessionLocal() as db:
        row = (await db.scalars(select(Diagnostic).where(Diagnostic.vehicle_id == world["vehicle_id"]))).first()
        assert row is not None
        assert json.loads(row.ai_response)["model"] == "rule-based-fallback"


@pytest.mark.asyncio
async def test_diagnose_entitlement_and_ownership(monkeypatch) -> None:
    _mock_ai(monkeypatch, _ai_result())
    free = await _make_world(free_account=True)
    demo = await _make_world(role="demo")
    owner = await _make_world()
    other = await _make_world()
    async with _client() as client:
        assert (
            await client.post(
                free["base"], headers=_auth(free), json={"symptoms": "engine noise"}
            )
        ).status_code == 403
        assert (
            await client.post(
                demo["base"], headers=_auth(demo), json={"symptoms": "engine noise"}
            )
        ).status_code == 403
        assert (
            await client.post(
                owner["base"], headers=_auth(other), json={"symptoms": "engine noise"}
            )
        ).status_code == 404
        assert (
            await client.post(
                owner["base"], headers=_auth(owner), json={"symptoms": "no"}
            )
        ).status_code == 422


@pytest.mark.asyncio
async def test_add_to_service_from_items_conflict_and_not_found(monkeypatch) -> None:
    world = await _make_world()
    other = await _make_world()
    demo = await _make_world(role="demo")
    _mock_ai(monkeypatch, _ai_result())
    async with _client() as client:
        created = await client.post(
            world["base"], headers=_auth(world), json={"symptoms": "rough idle"}
        )
        assert created.status_code == 200, created.text
        diag_id = (await client.get(world["base"], headers=_auth(world))).json()[0]["id"]

        added = await client.post(
            f"{world['base']}/{diag_id}/add-to-service",
            headers=_auth(world),
            json={"notes": "booked in", "service_date": "2026-12-25T09:00:00Z"},
        )
        assert added.status_code == 200, added.text
        assert added.json()["added_to_service"] is True
        service_id = added.json()["linked_service_id"]
        assert service_id

        again = await client.post(
            f"{world['base']}/{diag_id}/add-to-service",
            headers=_auth(world),
            json={},
        )
        assert again.status_code == 409

        missing = await client.post(
            f"{world['base']}/nope/add-to-service", headers=_auth(world), json={}
        )
        assert missing.status_code == 404

        cross = await client.post(
            f"{other['base']}/{diag_id}/add-to-service", headers=_auth(other), json={}
        )
        assert cross.status_code == 404

        demo_denied = await client.post(
            f"{world['base']}/{diag_id}/add-to-service", headers=_auth(demo), json={}
        )
        assert demo_denied.status_code == 403

    async with SessionLocal() as db:
        service = await db.get(ServiceRecord, service_id)
        assert service is not None
        assert service.status == "scheduled"
        assert service.service_date == date(2026, 12, 25)
        assert service.odometer_km == 12345
        assert service.cost == 250.0
        assert service.notes == "booked in"
        assert json.loads(service.steps) == ["replace spark plug"]
        items = list(
            (await db.scalars(
                select(ServiceItem).where(ServiceItem.service_id == service_id)
            )).all()
        )
        # Duplicate part entries are de-duplicated.
        assert len(items) == 1
        assert items[0].name == "Spark Plug"
        assert items[0].part_no == "SP-1"


@pytest.mark.asyncio
async def test_add_to_service_falls_back_to_parts_needed(monkeypatch) -> None:
    world = await _make_world()
    _mock_ai(
        monkeypatch,
        _ai_result(
            summary="Worn pads",
            items=[],
            parts_needed=["brake pad", "rotor"],
            recommended_actions=[],
            estimated_cost=0.0,
        ),
    )
    async with _client() as client:
        created = await client.post(
            world["base"], headers=_auth(world), json={"symptoms": "brake squeal"}
        )
        assert created.status_code == 200, created.text
        diag = (await client.get(world["base"], headers=_auth(world))).json()[0]
        added = await client.post(
            f"{world['base']}/{diag['id']}/add-to-service",
            headers=_auth(world),
            json={},
        )
        assert added.status_code == 200, added.text
        service_id = added.json()["linked_service_id"]

    async with SessionLocal() as db:
        service = await db.get(ServiceRecord, service_id)
        assert service is not None
        assert service.service_date == date.today()
        assert service.steps is None
        items = list(
            (await db.scalars(
                select(ServiceItem).where(ServiceItem.service_id == service_id)
            )).all()
        )
        assert [i.name for i in items] == ["brake pad", "rotor"]
        assert all(i.part_no is None for i in items)


@pytest.mark.asyncio
async def test_resolve_and_delete_diagnostic(monkeypatch) -> None:
    world = await _make_world()
    other = await _make_world()
    demo = await _make_world(role="demo")
    _mock_ai(monkeypatch, _ai_result())
    async with _client() as client:
        await client.post(world["base"], headers=_auth(world), json={"symptoms": "rough idle"})
        diag_id = (await client.get(world["base"], headers=_auth(world))).json()[0]["id"]

        resolved = await client.post(
            f"{world['base']}/{diag_id}/resolve", headers=_auth(world)
        )
        assert resolved.status_code == 200, resolved.text
        assert resolved.json()["status"] == "resolved"
        assert resolved.json()["resolved_at"] is not None

        assert (
            await client.post(f"{world['base']}/missing/resolve", headers=_auth(world))
        ).status_code == 404
        assert (
            await client.post(f"{other['base']}/{diag_id}/resolve", headers=_auth(other))
        ).status_code == 404
        assert (
            await client.post(f"{world['base']}/{diag_id}/resolve", headers=_auth(demo))
        ).status_code == 403

        assert (
            await client.delete(f"{world['base']}/missing", headers=_auth(world))
        ).status_code == 404
        assert (
            await client.delete(f"{other['base']}/{diag_id}", headers=_auth(other))
        ).status_code == 404
        assert (
            await client.delete(f"{world['base']}/{diag_id}", headers=_auth(demo))
        ).status_code == 403
        assert (
            await client.delete(f"{world['base']}/{diag_id}", headers=_auth(world))
        ).status_code == 204
        assert (await client.get(world["base"], headers=_auth(world))).json() == []


@pytest.mark.asyncio
async def test_auto_resolve_helper_marks_completed_service_diagnostic() -> None:
    from app.api.v1.diagnostics import _auto_resolve

    world = await _make_world()
    async with SessionLocal() as db:
        service = ServiceRecord(
            vehicle_id=world["vehicle_id"],
            service_date=date.today(),
            odometer_km=12345,
            service_type="repair",
            status="completed",
        )
        db.add(service)
        await db.flush()
        diag = Diagnostic(
            vehicle_id=world["vehicle_id"],
            symptoms="rough idle",
            ai_response="{}",
            summary="Misfire",
            linked_service_id=service.id,
            status="open",
        )
        db.add(diag)
        await db.commit()
        await db.refresh(diag)

        await _auto_resolve(db, None)
        await _auto_resolve(db, diag.id)
        assert diag.status == "resolved"
        assert diag.resolved_at is not None
        # Calling again on an already-resolved diagnostic is a no-op.
        await _auto_resolve(db, diag.id)
