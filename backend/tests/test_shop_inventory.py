"""AUT-2404: shop inventory models + API.

Full lifecycle: create item (with initial movement), low-stock flagging,
adjustment movement, insufficient-stock rejection, listing/filters, movement
history, delete.

Runs against an isolated SQLite file (aiosqlite) so it never touches shared
Postgres. Mirrors the isolation approach used by test_device_verify_api.py.
"""

import os
import tempfile

import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine  # noqa: E402

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
os.environ.setdefault("SECRET_KEY", "test-secret")

from app.db.session import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.api.deps import get_current_user  # noqa: E402
from app.core.security import create_access_token  # noqa: E402

USER_ID = "shop-user-1"


class _FakeUser:
    id = USER_ID
    is_active = True
    role = "admin"
    free_account = False
    social_banned = False


def _token() -> str:
    return create_access_token(USER_ID)


@pytest_asyncio.fixture
async def client():
    db_path = tempfile.mkstemp(suffix=".db", prefix="autobrain-shop-inv-")[1]
    os.unlink(db_path)
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}")
    SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def _override_get_db():
        async with SessionLocal() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_current_user] = lambda: _FakeUser()

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        c.headers["Authorization"] = f"Bearer {_token()}"
        yield c

    await engine.dispose()


def _item_payload(**overrides) -> dict:
    base = {
        "sku": "BRK-001",
        "name": "Front brake pads",
        "category": "brakes",
        "quantity": 10,
        "reorder_point": 4,
        "unit_cost": 25.0,
        "unit_price": 80.0,
        "supplier": "AutoParts Co",
    }
    base.update(overrides)
    return base


@pytest.mark.asyncio
async def test_create_and_get(client):
    r = await client.post("/api/v1/shop/inventory", json=_item_payload())
    assert r.status_code == 201, r.text
    data = r.json()
    assert data["id"]
    assert data["name"] == "Front brake pads"
    assert data["quantity"] == 10
    assert data["low_stock"] is False
    assert data["reorder_point"] == 4

    r2 = await client.get(f"/api/v1/shop/inventory/{data['id']}")
    assert r2.status_code == 200
    assert r2.json()["sku"] == "BRK-001"


@pytest.mark.asyncio
async def test_low_stock_flag(client):
    r = await client.post("/api/v1/shop/inventory", json=_item_payload(quantity=2, reorder_point=4))
    assert r.status_code == 201
    assert r.json()["low_stock"] is True

    r = await client.get("/api/v1/shop/inventory/low-stock")
    assert r.status_code == 200
    assert len(r.json()) == 1
    assert r.json()[0]["quantity"] == 2


@pytest.mark.asyncio
async def test_movement_adjust_and_history(client):
    r = await client.post("/api/v1/shop/inventory", json=_item_payload(quantity=0))
    item_id = r.json()["id"]

    r = await client.post(
        f"/api/v1/shop/inventory/{item_id}/movements",
        json={"delta": 6, "reason": "purchase", "reference": "PO-123"},
    )
    assert r.status_code == 200
    assert r.json()["quantity"] == 6

    r = await client.post(
        f"/api/v1/shop/inventory/{item_id}/movements",
        json={"delta": -3, "reason": "sale", "reference": "INV-55"},
    )
    assert r.status_code == 200
    assert r.json()["quantity"] == 3
    assert r.json()["low_stock"] is True

    r = await client.get(f"/api/v1/shop/inventory/{item_id}/movements")
    assert r.status_code == 200
    movements = r.json()
    assert len(movements) == 2
    by_reason = {m["reason"]: m["delta"] for m in movements}
    assert by_reason == {"sale": -3, "purchase": 6}


@pytest.mark.asyncio
async def test_insufficient_stock_rejected(client):
    r = await client.post("/api/v1/shop/inventory", json=_item_payload(quantity=2))
    item_id = r.json()["id"]
    r = await client.post(
        f"/api/v1/shop/inventory/{item_id}/movements",
        json={"delta": -5, "reason": "sale"},
    )
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_create_initial_stock_records_purchase(client):
    r = await client.post("/api/v1/shop/inventory", json=_item_payload(quantity=5))
    item_id = r.json()["id"]
    r = await client.get(f"/api/v1/shop/inventory/{item_id}/movements")
    assert r.status_code == 200
    assert len(r.json()) == 1
    assert r.json()[0]["reason"] == "purchase"
    assert r.json()[0]["delta"] == 5


@pytest.mark.asyncio
async def test_update_and_delete(client):
    r = await client.post("/api/v1/shop/inventory", json=_item_payload())
    item_id = r.json()["id"]

    r = await client.patch(f"/api/v1/shop/inventory/{item_id}", json={"reorder_point": 15})
    assert r.status_code == 200
    assert r.json()["reorder_point"] == 15
    assert r.json()["low_stock"] is True

    r = await client.delete(f"/api/v1/shop/inventory/{item_id}")
    assert r.status_code == 204
    r = await client.get(f"/api/v1/shop/inventory/{item_id}")
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_404_unknown_item(client):
    r = await client.get("/api/v1/shop/inventory/does-not-exist")
    assert r.status_code == 404
