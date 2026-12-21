"""AUT-1666 tests: shareable history packs (security controls + lifecycle).

Pure unit tests run without external services; integration tests use the
compose Postgres like the rest of the suite (MinIO/Redis are stubbed).
"""

import io
import json
import os
import uuid
import zipfile
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from urllib.parse import urlparse

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test-user:test-password@postgres:5432/autobrain")
os.environ.setdefault("SECRET_KEY", "test-secret-0123456789-0123456789-0123456789")
os.environ.setdefault("ADMIN_API_KEY", "test-admin-key-0123456789-0123456789")

import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from fastapi import FastAPI, HTTPException  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.api.deps import require_write  # noqa: E402
from app.api.v1 import history_pack as history_pack_api  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.core.logging import _RedactHistoryPackToken  # noqa: E402
from app.core.security import create_access_token, hash_password  # noqa: E402
from app.db.session import SessionLocal, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.history_pack import HistoryPack  # noqa: E402
from app.models.service import ServiceItem, ServiceRecord  # noqa: E402
from app.models.share import VehicleShare  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.vehicle import Vehicle  # noqa: E402
from app.schemas.history_pack import HistoryPackCreate  # noqa: E402
from app.services import history_pack as hp  # noqa: E402
from app.services.assets import export_assets  # noqa: E402


class FakeRedis:
    """In-memory stand-in for the subset of Redis used by history packs."""

    def __init__(self) -> None:
        self.store: dict[str, str] = {}

    def pipeline(self):
        parent = self

        class _Pipe:
            def __init__(self) -> None:
                self.keys: list[tuple[str, int | None]] = []

            def incr(self, key: str) -> None:
                self.keys.append((key, None))

            def expire(self, key: str, ttl: int) -> None:
                self.keys[-1] = (key, ttl)

            async def execute(self) -> list[int]:
                out = []
                for key, _ttl in self.keys:
                    val = int(parent.store.get(key, "0")) + 1
                    parent.store[key] = str(val)
                    out.append(val)
                return out

        return _Pipe()

    async def set(self, key: str, value: str, nx: bool = False, ex: int | None = None):
        if nx and key in self.store:
            return False
        self.store[key] = value
        return True

    async def get(self, key: str):
        return self.store.get(key)

    async def delete(self, key: str):
        self.store.pop(key, None)

    async def aclose(self) -> None:
        pass


# --- pure unit tests ---


def test_unit_token_entropy_and_hash() -> None:
    raw, hashed = hp.generate_token()
    assert len(raw) >= 43  # token_urlsafe(32) = 256 bits
    assert hashed == hp.hash_token(raw)
    assert raw not in hashed and len(hashed) == 64
    raw2, hashed2 = hp.generate_token()
    assert raw != raw2 and hashed != hashed2


def test_unit_schema_rejects_unknown_and_unconfirmed_optin() -> None:
    with pytest.raises(Exception):
        HistoryPackCreate(extra_field=1)
    with pytest.raises(Exception):
        HistoryPackCreate(include_fields=["rego"])
    with pytest.raises(Exception):
        HistoryPackCreate(expires_in_hours=0)
    with pytest.raises(Exception):
        HistoryPackCreate(expires_in_hours=721)
    ok = HistoryPackCreate(include_fields=["rego"], confirm_include_fields=True)
    assert ok.include_fields == ["rego"]
    assert ok.expires_in_hours == 168


def test_unit_serializer_excludes_pii_vin_and_photos() -> None:
    vehicle = SimpleNamespace(
        id="v1", make="Toyota", model="Corolla", nickname="Secret Nick",
        rego="SECRETREGO", vin="VINSECRET1234567", user_id="u1",
    )
    record = SimpleNamespace(
        id="s1", status="completed", service_date=date(2026, 1, 2),
        completed_date=date(2026, 1, 2), created_at=datetime(2026, 1, 2, tzinfo=timezone.utc),
        odometer_km=12345, service_type="scheduled", cost=199.0, currency="AUD",
        next_due_km=22345, next_due_date=date(2026, 7, 1),
        notes="VIN VINSECRET1234567 owner a@b.com",
        workshop="Owner Name Workshop", description="private",
        ai_prediction="raw internal", photo_keys=["receipts/secret.jpg"],
        items=[SimpleNamespace(name="Oil", quantity=1, unit_cost=50.0, kind="part",
                               part_no="P-1", labour_hours=1.0, labour_rate=100.0)],
    )
    now = datetime(2026, 12, 20, tzinfo=timezone.utc)
    payload = hp.build_pack_payload(vehicle, [record], now, [])
    blob = json.dumps(payload)
    for forbidden in ("VINSECRET", "SECRETREGO", "Secret Nick", "a@b.com",
                      "Owner Name Workshop", "secret.jpg", "ai_prediction", "raw internal"):
        assert forbidden not in blob
    assert payload["schema_version"] == hp.SCHEMA_VERSION
    assert payload["generated_at"].endswith("Z")
    assert payload["vehicle"] == {"label": "Toyota Corolla"}
    assert payload["records"][0]["id"] == "s1"
    assert payload["records"][0]["created_at"].endswith("Z")
    assert "photo_keys" not in payload["records"][0]
    assert "notes" not in payload["records"][0]
    assert "workshop" not in payload["records"][0]

    opted = hp.build_pack_payload(vehicle, [record], now, ["rego", "nickname"])
    assert opted["vehicle"] == {"label": "Secret Nick", "rego": "SECRETREGO"}
    assert "VINSECRET" not in json.dumps(opted)


def test_unit_render_zip_and_pdf() -> None:
    payload = {
        "schema_version": hp.SCHEMA_VERSION,
        "generated_at": "2026-12-20T00:00:00Z",
        "vehicle": {"label": "Toyota Corolla"},
        "records": [{"id": "s1", "status": "completed", "service_date": "2026-01-02",
                     "completed_date": "2026-01-02", "created_at": "2026-01-02T00:00:00Z",
                     "odometer_km": 123, "service_type": "scheduled", "cost": 10.0,
                     "currency": "AUD", "next_due_km": None, "next_due_date": None,
                     "items": [{"name": "Oil", "quantity": 2, "unit_cost": 5.0,
                                "kind": "part", "part_no": "P1"}]}],
    }
    zipped, ctype = hp.render_pack(payload, "zip")
    assert ctype == "application/zip"
    with zipfile.ZipFile(io.BytesIO(zipped)) as zf:
        assert sorted(zf.namelist()) == ["manifest.json", "service-history.csv"]
        assert json.loads(zf.read("manifest.json")) == payload
    pdf, ctype = hp.render_pack(payload, "pdf")
    assert ctype == "application/pdf"
    assert pdf[:4] == b"%PDF"


@pytest.mark.asyncio
async def test_unit_public_rate_limits_429_and_fail_closed(monkeypatch) -> None:
    counts: dict[str, int] = {}

    async def fake_bump(key: str, ttl: int) -> int:
        assert ttl <= 60
        counts[key] = counts.get(key, 0) + 1
        return counts[key]

    monkeypatch.setattr(hp, "_bump", fake_bump)
    for i in range(hp.PUBLIC_IP_LIMIT_PER_MINUTE):
        await hp.enforce_public_rate_limit("1.2.3.4", f"{i:016x}" + "0" * 48)
    with pytest.raises(HTTPException) as exc:
        await hp.enforce_public_rate_limit("1.2.3.4", f"{hp.PUBLIC_IP_LIMIT_PER_MINUTE:016x}" + "0" * 48)
    assert exc.value.status_code == 429
    assert exc.value.headers.get("Retry-After")

    # Token limit is independent per IP.
    th = "a" * 64
    for i in range(hp.PUBLIC_TOKEN_LIMIT_PER_MINUTE):
        await hp.enforce_public_rate_limit(f"10.0.0.{i}", th)
    with pytest.raises(HTTPException) as exc:
        await hp.enforce_public_rate_limit("10.0.0.99", th)
    assert exc.value.status_code == 429

    async def broken(key: str, ttl: int) -> int:
        raise RuntimeError("redis down")

    monkeypatch.setattr(hp, "_bump", broken)
    with pytest.raises(HTTPException) as exc:
        await hp.enforce_public_rate_limit("9.9.9.9", th)
    assert exc.value.status_code == 503


@pytest.mark.asyncio
async def test_unit_create_rate_limit(monkeypatch) -> None:
    counts: dict[str, int] = {}

    async def fake_bump(key: str, ttl: int) -> int:
        counts[key] = counts.get(key, 0) + 1
        return counts[key]

    monkeypatch.setattr(hp, "_bump", fake_bump)
    for _ in range(hp.CREATE_LIMIT_PER_HOUR):
        await hp.enforce_create_rate_limit("u1")
    with pytest.raises(HTTPException) as exc:
        await hp.enforce_create_rate_limit("u1")
    assert exc.value.status_code == 429


def test_unit_live_state_expiry_and_revocation() -> None:
    now = datetime(2026, 12, 20, tzinfo=timezone.utc)
    pack = HistoryPack(
        id="p1", vehicle_id="v1", user_id="u1", token_hash="h", object_key="k",
        format="zip", content_type="application/zip", schema_version=hp.SCHEMA_VERSION,
        expires_at=now + timedelta(seconds=1), revoked_at=None,
    )
    assert hp._is_live(pack, now)
    assert not hp._is_live(pack, now + timedelta(seconds=2))
    pack.expires_at = now + timedelta(hours=1)
    pack.revoked_at = now
    assert not hp._is_live(pack, now)


def test_unit_flag_off_routes_404(monkeypatch) -> None:
    monkeypatch.setattr(settings, "HISTORY_PACK_ENABLED", False)
    test_app = FastAPI()
    test_app.include_router(history_pack_api.router, prefix="/api/v1")

    async def fake_db():
        yield None

    test_app.dependency_overrides[get_db] = fake_db
    test_app.dependency_overrides[require_write] = lambda: User(
        id="u1", email="u@example.com", display_name="U", hashed_password="x"
    )
    client = TestClient(test_app)
    assert client.post("/api/v1/vehicles/v1/history-pack", json={}).status_code == 404
    assert client.delete("/api/v1/vehicles/v1/history-pack/p1").status_code == 404
    assert client.get("/api/v1/history-packs/anytoken").status_code == 404


def test_unit_assets_backup_excludes_history_packs() -> None:
    class _Obj:
        def __init__(self, name):
            self.object_name = name
            self.last_modified = datetime(2026, 8, 1, tzinfo=timezone.utc)

    class _Resp:
        def __init__(self, data):
            self._data = data

        def read(self):
            return self._data

        def close(self):
            pass

        def release_conn(self):
            pass

    class _Client:
        def __init__(self):
            self.store = {"vehicles/v1/photo.jpg": b"img", "history-packs/p1.zip": b"pack"}

        def list_objects(self, bucket):
            return iter(_Obj(n) for n in self.store)

        def get_object(self, bucket, name):
            return _Resp(self.store[name])

    import tarfile

    archive = export_assets(_Client())
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        names = tar.getnames()
    assert names == ["vehicles/v1/photo.jpg"]


def test_unit_access_log_filter_redacts_token() -> None:
    import logging

    record = logging.LogRecord(
        "uvicorn.access", logging.INFO, __file__, 1, "%s %s %s",
        ("127.0.0.1:1", "GET", "/api/v1/history-packs/SECRETTOKEN?x=1"), None,
    )
    assert _RedactHistoryPackToken().filter(record) is True
    assert "SECRETTOKEN" not in str(record.args)
    assert "/api/v1/history-packs/[REDACTED]" in str(record.args)


# --- integration tests (Postgres; MinIO/Redis stubbed) ---


@pytest_asyncio.fixture(scope="function", loop_scope="function")
async def schema():
    """Ensure the real DB schema exists (full-suite CI starts with an empty DB)."""
    from app import models as _models  # noqa: F401
    from app.db.session import Base, engine

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


@pytest.fixture
def fake_env(monkeypatch):
    store: dict[str, bytes] = {}
    redis = FakeRedis()

    async def fake_upload(key: str, data: bytes, content_type: str) -> str:
        store[key] = data
        return "ignored"

    async def fake_delete(key: str) -> None:
        store.pop(key, None)

    async def fake_get(key: str) -> bytes:
        if key not in store:
            raise KeyError(key)
        return store[key]

    class _Obj:
        def __init__(self, name: str) -> None:
            self.object_name = name

    class _Minio:
        def list_objects(self, bucket, prefix=""):
            return [_Obj(n) for n in list(store) if n.startswith(prefix)]

    monkeypatch.setattr(hp, "_redis", lambda: redis)
    monkeypatch.setattr(hp, "upload_object", fake_upload)
    monkeypatch.setattr(hp, "delete_object", fake_delete)
    monkeypatch.setattr(hp, "get_object", fake_get)
    monkeypatch.setattr(hp, "get_minio", lambda: _Minio())
    monkeypatch.setattr(history_pack_api, "get_object", fake_get)
    monkeypatch.setattr(settings, "HISTORY_PACK_ENABLED", True)
    return SimpleNamespace(store=store, redis=redis)


async def _make_user(db, prefix: str) -> User:
    suffix = uuid.uuid4().hex[:8]
    user = User(
        email=f"{prefix}-{suffix}@example.com",
        display_name=f"Owner {prefix} {suffix}",
        hashed_password=hash_password("hunter22"),
        max_vehicles=5,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def _seed_vehicle(db, owner: User, *, with_secret: bool = True):
    suffix = uuid.uuid4().hex[:8]
    vehicle = Vehicle(
        user_id=owner.id, nickname="SecretNickname" if with_secret else "Daily",
        make="Toyota", model="Corolla", rego="SECRETREGO", vin="VINSECRET12345678",
    )
    db.add(vehicle)
    await db.commit()
    await db.refresh(vehicle)
    record = ServiceRecord(
        vehicle_id=vehicle.id, service_date=date(2026, 1, 2), odometer_km=12345,
        service_type="scheduled", status="completed", completed_date=date(2026, 1, 2),
        cost=199.0, currency="AUD", next_due_km=22345, next_due_date=date(2026, 7, 1),
        notes=f"VIN VINSECRET12345678 owner {owner.email}",
        workshop="Owner Name Workshop", description="private description",
        ai_prediction="raw internal prediction", photo_keys=[f"receipts/{suffix}.jpg"],
    )
    db.add(record)
    await db.flush()
    db.add(ServiceItem(service_id=record.id, name="Oil", quantity=1, unit_cost=50.0,
                       kind="part", part_no="P-1"))
    await db.commit()
    return vehicle


@pytest.mark.asyncio
async def test_flow_create_public_fetch_revoke_and_privacy(schema, fake_env) -> None:
    async with SessionLocal() as db:
        owner = await _make_user(db, "hp-owner")
        other = await _make_user(db, "hp-other")
        viewer = await _make_user(db, "hp-viewer")
        vehicle = await _seed_vehicle(db, owner)
        db.add(VehicleShare(vehicle_id=vehicle.id, invitee_user_id=viewer.id, status="accepted"))
        await db.commit()
        owner_token = create_access_token(owner.id)
        other_token = create_access_token(other.id)
        viewer_token = create_access_token(viewer.id)
        vehicle_id = vehicle.id
        owner_id = owner.id
        owner_email = owner.email

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        unauth = await client.post(f"/api/v1/vehicles/{vehicle_id}/history-pack", json={})
        assert unauth.status_code == 401

        for tok in (other_token, viewer_token):
            denied = await client.post(
                f"/api/v1/vehicles/{vehicle_id}/history-pack", json={},
                headers={"Authorization": f"Bearer {tok}"},
            )
            assert denied.status_code == 404

        headers = {"Authorization": f"Bearer {owner_token}"}
        unconfirmed = await client.post(
            f"/api/v1/vehicles/{vehicle_id}/history-pack",
            json={"include_fields": ["rego"]}, headers=headers,
        )
        assert unconfirmed.status_code == 422

        created = await client.post(
            f"/api/v1/vehicles/{vehicle_id}/history-pack", json={}, headers=headers
        )
        assert created.status_code == 201, created.text
        body = created.json()
        assert set(body) == {"id", "url", "expires_at"}
        path = urlparse(body["url"]).path
        raw_token = path.rsplit("/", 1)[-1]
        assert len(raw_token) >= 43
        assert body["url"].endswith(path)

        async with SessionLocal() as db:
            pack = await db.scalar(select(HistoryPack).where(HistoryPack.id == body["id"]))
            assert pack is not None
            assert pack.token_hash == hp.hash_token(raw_token)
            assert pack.token_hash != raw_token
            assert pack.user_id == owner_id
            assert pack.object_key == f"history-packs/{pack.id}.zip"
            assert pack.token_hash not in body["url"]
            assert pack.object_key not in body["url"]

        fetched = await client.get(path)
        assert fetched.status_code == 200
        assert fetched.headers["content-type"].startswith("application/zip")
        assert fetched.headers["cache-control"] == "no-store"
        assert fetched.headers["referrer-policy"] == "no-referrer"
        assert fetched.headers["x-robots-tag"] == "noindex, nofollow"
        assert fetched.headers["x-content-type-options"] == "nosniff"
        assert fetched.headers["content-disposition"].startswith("attachment;")

        with zipfile.ZipFile(io.BytesIO(fetched.content)) as zf:
            names = zf.namelist()
            assert sorted(names) == ["manifest.json", "service-history.csv"]
            manifest_blob = zf.read("manifest.json").decode("utf-8")
            payload = json.loads(manifest_blob)
            assert not any(n.startswith("images/") for n in names)
        for forbidden in ("VINSECRET", "SECRETREGO", "SecretNickname", owner_email,
                          "Owner Name Workshop", "private description", "raw internal",
                          "receipts/", ".jpg"):
            assert forbidden not in manifest_blob
        assert payload["vehicle"] == {"label": "Toyota Corolla"}
        assert payload["schema_version"] == hp.SCHEMA_VERSION
        assert payload["records"][0]["created_at"].endswith("Z")
        assert payload["records"][0]["completed_date"] == "2026-01-02"
        assert payload["records"][0]["items"][0]["part_no"] == "P-1"

        # unknown token uniform 404
        unknown = await client.get("/api/v1/history-packs/not-a-real-token")
        assert unknown.status_code == 404

        # non-owner revoke 404; viewer 404
        for tok in (other_token, viewer_token):
            r = await client.delete(
                f"/api/v1/vehicles/{vehicle_id}/history-pack/{body['id']}",
                headers={"Authorization": f"Bearer {tok}"},
            )
            assert r.status_code == 404

        # wrong vehicle id for pack -> 404
        async with SessionLocal() as db:
            other_vehicle = await _seed_vehicle(db, owner, with_secret=False)
            other_vehicle_id = other_vehicle.id
        wrong = await client.delete(
            f"/api/v1/vehicles/{other_vehicle_id}/history-pack/{body['id']}", headers=headers
        )
        assert wrong.status_code == 404

        revoked = await client.delete(
            f"/api/v1/vehicles/{vehicle_id}/history-pack/{body['id']}", headers=headers
        )
        assert revoked.status_code == 204
        again = await client.delete(
            f"/api/v1/vehicles/{vehicle_id}/history-pack/{body['id']}", headers=headers
        )
        assert again.status_code == 204
        assert all(not k.startswith("history-packs/") for k in fake_env.store)
        gone = await client.get(path)
        assert gone.status_code == 404
        revoked_row = await client.get(path)
        assert revoked_row.status_code == 404
        # revoked and unknown responses are uniform
        assert gone.json() == unknown.json()

        # opt-in rego/nickname with explicit confirmation
        optin = await client.post(
            f"/api/v1/vehicles/{vehicle_id}/history-pack",
            json={"include_fields": ["rego", "nickname"], "confirm_include_fields": True,
                  "format": "pdf"},
            headers=headers,
        )
        assert optin.status_code == 201, optin.text
        optin_path = urlparse(optin.json()["url"]).path
        pdf = await client.get(optin_path)
        assert pdf.status_code == 200
        assert pdf.content[:4] == b"%PDF"
        assert pdf.headers["content-type"].startswith("application/pdf")

        async with SessionLocal() as db:
            opt_pack = await db.scalar(
                select(HistoryPack).where(HistoryPack.id == optin.json()["id"])
            )
            assert opt_pack.included_fields == ["rego", "nickname"]
            assert opt_pack.consent_at is not None
            assert opt_pack.consent_policy_version == hp.CONSENT_POLICY_VERSION


@pytest.mark.asyncio
async def test_flow_expiry_returns_404(schema, fake_env) -> None:
    async with SessionLocal() as db:
        owner = await _make_user(db, "hp-exp")
        vehicle = await _seed_vehicle(db, owner)
        token = create_access_token(owner.id)
        vehicle_id = vehicle.id

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        created = await client.post(
            f"/api/v1/vehicles/{vehicle_id}/history-pack",
            json={"expires_in_hours": 1},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert created.status_code == 201, created.text
        path = urlparse(created.json()["url"]).path
        assert (await client.get(path)).status_code == 200
        async with SessionLocal() as db:
            pack = await db.scalar(
                select(HistoryPack).where(HistoryPack.id == created.json()["id"])
            )
            pack.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
            await db.commit()
        expired = await client.get(path)
        assert expired.status_code == 404


@pytest.mark.asyncio
async def test_flow_active_cap_and_oversize_rejection(schema, fake_env, monkeypatch) -> None:
    async with SessionLocal() as db:
        owner = await _make_user(db, "hp-cap")
        vehicle = await _seed_vehicle(db, owner)
        token = create_access_token(owner.id)
        vehicle_id = vehicle.id

    headers = {"Authorization": f"Bearer {token}"}
    monkeypatch.setattr(hp, "ACTIVE_PACK_CAP", 1)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        first = await client.post(
            f"/api/v1/vehicles/{vehicle_id}/history-pack", json={}, headers=headers
        )
        assert first.status_code == 201, first.text
        second = await client.post(
            f"/api/v1/vehicles/{vehicle_id}/history-pack", json={}, headers=headers
        )
        assert second.status_code == 409

    async with SessionLocal() as db:
        owner2 = await _make_user(db, "hp-big")
        vehicle2 = await _seed_vehicle(db, owner2)
        rec = ServiceRecord(
            vehicle_id=vehicle2.id, service_date=date(2026, 2, 1), odometer_km=1,
            service_type="scheduled", status="completed",
        )
        db.add(rec)
        await db.commit()
        token2 = create_access_token(owner2.id)
        vehicle2_id = vehicle2.id

    monkeypatch.setattr(hp, "MAX_RECORDS", 1)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        too_big = await client.post(
            f"/api/v1/vehicles/{vehicle2_id}/history-pack", json={},
            headers={"Authorization": f"Bearer {token2}"},
        )
        assert too_big.status_code == 422


@pytest.mark.asyncio
async def test_flow_cleanup_job_removes_expired_revoked_and_orphans(schema, fake_env) -> None:
    async with SessionLocal() as db:
        owner = await _make_user(db, "hp-clean")
        vehicle = await _seed_vehicle(db, owner)
        token = create_access_token(owner.id)
        vehicle_id = vehicle.id

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        headers = {"Authorization": f"Bearer {token}"}
        live = await client.post(
            f"/api/v1/vehicles/{vehicle_id}/history-pack", json={}, headers=headers
        )
        expired = await client.post(
            f"/api/v1/vehicles/{vehicle_id}/history-pack", json={}, headers=headers
        )
        revoked = await client.post(
            f"/api/v1/vehicles/{vehicle_id}/history-pack", json={}, headers=headers
        )
        assert live.status_code == expired.status_code == revoked.status_code == 201
        await client.delete(
            f"/api/v1/vehicles/{vehicle_id}/history-pack/{revoked.json()['id']}",
            headers=headers,
        )
        async with SessionLocal() as db:
            row = await db.scalar(
                select(HistoryPack).where(HistoryPack.id == expired.json()["id"])
            )
            row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
            await db.commit()
        fake_env.store["history-packs/orphan.zip"] = b"orphan"

        async with SessionLocal() as db:
            summary = await hp.purge_expired_history_packs(db)
            remaining = list((await db.scalars(select(HistoryPack.id))).all())
        assert summary["deleted"] >= 2
        assert summary["orphans_deleted"] >= 1
        assert live.json()["id"] in remaining
        assert expired.json()["id"] not in remaining
        assert revoked.json()["id"] not in remaining
        assert not any("orphan" in k for k in fake_env.store)
        assert any(live.json()["id"] in k for k in fake_env.store)


@pytest.mark.asyncio
async def test_flow_redis_down_public_fetch_fails_closed(schema, fake_env, monkeypatch) -> None:
    async def broken(key: str, ttl: int) -> int:
        raise RuntimeError("redis down")

    monkeypatch.setattr(hp, "_bump", broken)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get("/api/v1/history-packs/sometoken")
        assert resp.status_code == 503
