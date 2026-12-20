"""AUT-1577: OBD coverage for settings, code CRUD, not-found/403 matrix and migration."""

import uuid
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token
from app.db.session import Base, get_db
from app.main import app
from app.models.obd import ObdCode
from app.models.user import User
from app.models.vehicle import Vehicle
from app.services.rate_limit import require_ai_rate_limit

BACKEND_DIR = Path(__file__).resolve().parent.parent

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


async def _make_world(
    *,
    obd_enabled: bool = True,
    obd_auto_connect: bool = False,
    role: str = "user",
    free_account: bool = False,
) -> dict:
    suffix = uuid.uuid4().hex[:8]
    async with SessionLocal() as db:
        user = User(
            email=f"obd1577-{suffix}@example.com",
            display_name="OBD Coverage",
            hashed_password="x",
            role=role,
            max_vehicles=3,
            obd_enabled=obd_enabled,
            obd_auto_connect=obd_auto_connect,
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
        "user_id": user_id,
        "vehicle_id": vehicle_id,
        "base": f"/api/v1/vehicles/{vehicle_id}/obd",
        "headers": {"Authorization": f"Bearer {create_access_token(user_id)}"},
    }


def _client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def _auth(world: dict) -> dict:
    return {"Authorization": f"Bearer {world['token']}"}


@pytest.mark.asyncio
async def test_settings_and_vin_paths() -> None:
    world = await _make_world(obd_auto_connect=True)
    disabled = await _make_world(obd_enabled=False)
    demo = await _make_world(role="demo")
    other = await _make_world()
    async with _client() as client:
        r = await client.get(f"{world['base']}/settings")
        assert r.status_code == 401

        r = await client.get(f"{world['base']}/settings", headers=_auth(world))
        assert r.status_code == 200, r.text
        assert r.json() == {"enabled": True, "auto_connect": True}

        r = await client.get(f"{world['base']}/settings", headers=_auth(other))
        assert r.status_code == 404

        r = await client.post(
            f"{world['base']}/vin", headers=_auth(world), json={"vin": "1HGCM82633A004352"}
        )
        assert r.status_code == 200, r.text
        assert r.json()["vin"] == "1HGCM82633A004352"

        # Subsequent manual update overwrites the VIN.
        r = await client.post(
            f"{world['base']}/vin", headers=_auth(world), json={"vin": "JH2PC50A0MK000000"}
        )
        assert r.status_code == 200
        assert r.json()["vin"] == "JH2PC50A0MK000000"

        r = await client.post(
            f"{world['base']}/vin", headers=_auth(world), json={"vin": "ABC"}
        )
        assert r.status_code == 422

        r = await client.post(
            f"{disabled['base']}/vin",
            headers=_auth(disabled),
            json={"vin": "1HGCM82633A004352"},
        )
        assert r.status_code == 403

        r = await client.post(
            f"{demo['base']}/vin", headers=_auth(demo), json={"vin": "1HGCM82633A004352"}
        )
        assert r.status_code == 403

        r = await client.post(
            f"{world['base']}/vin", headers=_auth(other), json={"vin": "1HGCM82633A004352"}
        )
        assert r.status_code == 404


@pytest.mark.asyncio
async def test_code_crud_and_not_found_matrix() -> None:
    world = await _make_world()
    other = await _make_world()
    disabled = await _make_world(obd_enabled=False)
    demo = await _make_world(role="demo")
    headers = _auth(world)
    base = world["base"]
    async with _client() as client:
        manual = await client.post(
            f"{base}/codes",
            headers=headers,
            json={"code": "p0420", "description": "Custom desc", "source": "manual"},
        )
        assert manual.status_code == 201, manual.text
        code_id = manual.json()["id"]
        assert manual.json()["code"] == "P0420"
        assert manual.json()["description"] == "Custom desc"
        assert manual.json()["source"] == "manual"

        auto = await client.post(f"{base}/codes", headers=headers, json={"code": "p0301"})
        assert auto.status_code == 201
        assert auto.json()["description"] == "Cylinder 1 misfire detected"

        found = await client.get(f"{base}/codes?q=p03", headers=headers)
        assert found.status_code == 200
        assert [c["code"] for c in found.json()] == ["P0301"]

        assert (await client.get(f"{base}/codes")).status_code == 401
        assert (await client.get(f"{base}/codes", headers=_auth(other))).status_code == 404

        patched = await client.patch(
            f"{base}/codes/{code_id}",
            headers=headers,
            json={"description": "Updated desc", "is_resolved": True},
        )
        assert patched.status_code == 200, patched.text
        assert patched.json()["description"] == "Updated desc"
        assert patched.json()["is_resolved"] is True

        missing = await client.patch(
            f"{base}/codes/nope", headers=headers, json={"description": "x"}
        )
        assert missing.status_code == 404

        foreign = await client.patch(
            f"{base}/codes/{auto.json()['id']}",
            headers=_auth(other),
            json={"description": "x"},
        )
        assert foreign.status_code == 404

        demo_patch = await client.patch(
            f"{base}/codes/{code_id}", headers=_auth(demo), json={"description": "x"}
        )
        assert demo_patch.status_code == 403

        deleted = await client.delete(f"{base}/codes/{code_id}", headers=headers)
        assert deleted.status_code == 204
        assert (await client.delete(f"{base}/codes/{code_id}", headers=headers)).status_code == 404

        # A code that exists on another vehicle must not be modifiable via this vehicle URL.
        other_code = await client.post(
            f"{other['base']}/codes", headers=_auth(other), json={"code": "P0171"}
        )
        assert other_code.status_code == 201
        cross = await client.delete(
            f"{base}/codes/{other_code.json()['id']}", headers=_auth(world)
        )
        assert cross.status_code == 404
        cross_patch = await client.patch(
            f"{base}/codes/{other_code.json()['id']}",
            headers=headers,
            json={"is_resolved": True},
        )
        assert cross_patch.status_code == 404

        bulk = await client.delete(f"{base}/codes", headers=headers)
        assert bulk.status_code == 204
        assert (await client.get(f"{base}/codes", headers=headers)).json() == []

        assert (await client.delete(f"{disabled['base']}/codes", headers=_auth(disabled))).status_code == 403
        assert (await client.delete(f"{base}/codes", headers=_auth(other))).status_code == 404


@pytest.mark.asyncio
async def test_read_codes_enriches_existing_blank_description() -> None:
    world = await _make_world()
    headers = _auth(world)
    async with SessionLocal() as db:
        db.add(ObdCode(vehicle_id=world["vehicle_id"], code="P0420", description=None, source="obd"))
        await db.commit()

    async with _client() as client:
        r = await client.post(
            f"{world['base']}/codes/read", headers=headers, json={"codes": ["p0420"]}
        )
        assert r.status_code == 200, r.text
        assert r.json()[0]["description"] == "Catalyst system efficiency below threshold (bank 1)"

        # Existing row that already has a description is returned untouched.
        r2 = await client.post(
            f"{world['base']}/codes/read", headers=headers, json={"codes": ["p0420"]}
        )
        assert r2.status_code == 200
        assert len(r2.json()) == 1

        disabled = await _make_world(obd_enabled=False)
        denied = await client.post(
            f"{disabled['base']}/codes/read",
            headers=_auth(disabled),
            json={"codes": ["P0301"]},
        )
        assert denied.status_code == 403

        demo = await _make_world(role="demo")
        denied = await client.post(
            f"{demo['base']}/codes/read",
            headers=_auth(demo),
            json={"codes": ["P0301"]},
        )
        assert denied.status_code == 403


@pytest.mark.asyncio
async def test_live_sessions_and_snapshots_auth_and_not_found() -> None:
    world = await _make_world()
    other = await _make_world()
    disabled = await _make_world(obd_enabled=False)
    demo = await _make_world(role="demo")
    headers = _auth(world)
    base = world["base"]
    async with _client() as client:
        # start_session: auth, demo, disabled, ownership
        assert (await client.post(f"{base}/sessions")).status_code == 401
        assert (await client.post(f"{base}/sessions", headers=_auth(demo))).status_code == 403
        assert (await client.post(f"{disabled['base']}/sessions", headers=_auth(disabled))).status_code == 403
        assert (await client.post(f"{base}/sessions", headers=_auth(other))).status_code == 404

        started = await client.post(f"{base}/sessions", headers=headers)
        assert started.status_code == 201, started.text
        sid = started.json()["id"]

        # Invalid list limit.
        assert (await client.get(f"{base}/sessions?limit=0", headers=headers)).status_code == 422
        # Foreign user cannot read or mutate the session.
        assert (await client.get(f"{base}/sessions/{sid}", headers=_auth(other))).status_code == 404
        assert (await client.post(f"{base}/sessions/{sid}/stop", headers=_auth(other))).status_code == 404
        assert (
            await client.post(
                f"{base}/sessions/{sid}/samples",
                headers=_auth(other),
                json={"samples": [{"rpm": 900}]},
            )
        ).status_code == 404
        assert (
            await client.get(f"{base}/sessions/{sid}/samples", headers=_auth(other))
        ).status_code == 404
        assert (
            await client.get(f"{base}/sessions/{sid}/export", headers=_auth(other))
        ).status_code == 404

        # Missing session paths.
        assert (await client.get(f"{base}/sessions/missing", headers=headers)).status_code == 404
        assert (await client.post(f"{base}/sessions/missing/stop", headers=headers)).status_code == 404
        assert (
            await client.post(
                f"{base}/sessions/missing/samples",
                headers=headers,
                json={"samples": [{"rpm": 900}]},
            )
        ).status_code == 404
        assert (
            await client.get(f"{base}/sessions/missing/samples", headers=headers)
        ).status_code == 404
        assert (
            await client.get(f"{base}/sessions/missing/export?fmt=kml", headers=headers)
        ).status_code == 404

        # Ingest guards: empty payload, demo/disabled account.
        assert (
            await client.post(
                f"{base}/sessions/{sid}/samples", headers=headers, json={"samples": []}
            )
        ).status_code == 422
        assert (
            await client.post(
                f"{base}/sessions/{sid}/samples",
                headers=_auth(demo),
                json={"samples": [{"rpm": 900}]},
            )
        ).status_code == 403
        assert (
            await client.post(
                f"{disabled['base']}/sessions/{sid}/samples",
                headers=_auth(disabled),
                json={"samples": [{"rpm": 900}]},
            )
        ).status_code == 403
        assert (
            await client.post(
                f"{disabled['base']}/sessions/missing/samples", headers=_auth(disabled),
                json={"samples": [{"rpm": 900}]},
            )
        ).status_code == 403
        assert (
            await client.post(
                f"{disabled['base']}/sessions/missing/stop", headers=_auth(disabled)
            )
        ).status_code == 403

        # Snapshot endpoints: auth/obd/ownership matrix.
        for path, payload in (
            ("freeze-frames", {"dtc": "P0301", "rpm": 1000}),
            ("readiness", {"mil": False, "dtc_count": 0, "ready": True}),
            ("mode6", [{"mid": "0x01", "tid": 1, "value": 1.0}]),
        ):
            assert (await client.post(f"{base}/{path}", headers=_auth(world), json=payload)).status_code == 201
            assert (await client.post(f"{demo['base']}/{path}", headers=_auth(demo), json=payload)).status_code == 403
            assert (await client.post(f"{disabled['base']}/{path}", headers=_auth(disabled), json=payload)).status_code == 403
            assert (await client.post(f"{base}/{path}", headers=_auth(other), json=payload)).status_code == 404
            assert (await client.get(f"{base}/{path}", headers=_auth(world))).status_code == 200
            assert (await client.get(f"{base}/{path}", headers=_auth(other))).status_code == 404
            assert (await client.get(f"{base}/{path}")).status_code == 401


def test_aut1568_migration_upgrade_and_downgrade(monkeypatch) -> None:
    import importlib.util

    path = BACKEND_DIR / "alembic" / "versions" / "aut1568_obd_live_sessions.py"
    spec = importlib.util.spec_from_file_location("_aut1568_migration", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # noqa: S602 — trusted local file
    assert mod.revision == "aut1568obd"
    assert mod.down_revision == "m3rge08"

    class _FakeOp:
        def __init__(self) -> None:
            self.created_tables: list[str] = []
            self.created_indexes: list[tuple[str, str]] = []
            self.dropped_tables: list[str] = []
            self.dropped_indexes: list[tuple[str, str]] = []

        def create_table(self, name: str, *cols, **kw) -> None:
            self.created_tables.append(name)

        def create_index(self, name: str, table: str, columns, **kw) -> None:
            self.created_indexes.append((name, table))

        def drop_index(self, name: str, table_name: str) -> None:
            self.dropped_indexes.append((name, table_name))

        def drop_table(self, name: str) -> None:
            self.dropped_tables.append(name)

    fake = _FakeOp()
    monkeypatch.setattr(mod, "op", fake)
    monkeypatch.setattr(mod, "_has_table", lambda name: False)
    mod.upgrade()
    assert fake.created_tables == ["obd_sessions", "obd_samples", "obd_snapshots"]
    assert ("ix_obd_sessions_vehicle_id", "obd_sessions") in fake.created_indexes
    assert ("ix_obd_samples_session_captured", "obd_samples") in fake.created_indexes
    assert ("ix_obd_snapshots_kind", "obd_snapshots") in fake.created_indexes

    monkeypatch.setattr(mod, "_has_table", lambda name: True)
    mod.downgrade()
    assert fake.dropped_tables == ["obd_snapshots", "obd_samples", "obd_sessions"]
    # Idempotent path: already-present tables are not recreated; absent tables are not dropped.
    before = (len(fake.created_tables), len(fake.dropped_tables))
    monkeypatch.setattr(mod, "_has_table", lambda name: True)
    mod.upgrade()
    monkeypatch.setattr(mod, "_has_table", lambda name: False)
    mod.downgrade()
    assert (len(fake.created_tables), len(fake.dropped_tables)) == before
    assert ("ix_obd_snapshots_kind", "obd_snapshots") in fake.dropped_indexes
    assert ("ix_obd_samples_session_captured", "obd_samples") in fake.dropped_indexes
