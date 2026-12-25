"""AUT-2106: cart + fitment lookup APIs for mobile.

Covers cart CRUD, ownership checks, and fitment lookup endpoints.
"""

import os

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://autobrain:autobrain@localhost:5432/autobrain")
os.environ.setdefault("SECRET_KEY", "test-secret")

import uuid  # noqa: E402

import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.core.security import create_access_token, hash_password  # noqa: E402
from app.db.session import SessionLocal, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.vehicle import Vehicle  # noqa: E402


@pytest_asyncio.fixture(scope="module", autouse=True, loop_scope="session")
async def _init_schema() -> None:
    await init_db()


async def _world() -> dict:
    suffix = uuid.uuid4().hex[:8]
    async with SessionLocal() as db:
        user = User(
            email=f"cart-{suffix}@example.com",
            display_name="Cart Owner",
            hashed_password=hash_password("hunter22"),
            max_vehicles=3,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        vehicle = Vehicle(
            user_id=user.id,
            nickname="Cart Car",
            make="Toyota",
            model="Corolla",
            year=2021,
            rego=f"CART{suffix[:4]}".upper(),
            powertrain="ICE",
        )
        db.add(vehicle)
        await db.commit()
        await db.refresh(vehicle)
        token = create_access_token(user.id)
        return {"token": token, "vehicle_id": vehicle.id, "user_id": user.id}


@pytest.mark.asyncio
async def test_cart_crud() -> None:
    w = await _world()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        headers = {"Authorization": f"Bearer {w['token']}"}

        # empty cart
        r = await client.get("/api/v1/cart", headers=headers)
        assert r.status_code == 200
        assert r.json() == {"items": [], "total": 0.0}

        # add item
        r = await client.post(
            "/api/v1/cart/items",
            headers=headers,
            json={
                "vehicle_id": w["vehicle_id"],
                "product_id": "oil-filter-1",
                "product_name": "Oil Filter",
                "price": 19.99,
                "quantity": 2,
            },
        )
        assert r.status_code == 201
        item = r.json()
        assert item["product_id"] == "oil-filter-1"
        assert item["quantity"] == 2
        assert item["vehicle_id"] == w["vehicle_id"]
        item_id = item["id"]

        # cart total
        r = await client.get("/api/v1/cart", headers=headers)
        assert r.status_code == 200
        body = r.json()
        assert len(body["items"]) == 1
        assert body["total"] == 39.98

        # idempotent add increments quantity
        r = await client.post(
            "/api/v1/cart/items",
            headers=headers,
            json={
                "vehicle_id": w["vehicle_id"],
                "product_id": "oil-filter-1",
                "product_name": "Oil Filter",
                "price": 19.99,
                "quantity": 1,
            },
        )
        assert r.status_code == 201
        assert r.json()["quantity"] == 3

        # update
        r = await client.patch(
            f"/api/v1/cart/items/{item_id}",
            headers=headers,
            json={"quantity": 5},
        )
        assert r.status_code == 200
        assert r.json()["quantity"] == 5

        # delete item
        r = await client.delete(f"/api/v1/cart/items/{item_id}", headers=headers)
        assert r.status_code == 204

        # empty again
        r = await client.get("/api/v1/cart", headers=headers)
        assert r.json()["items"] == []


@pytest.mark.asyncio
async def test_cart_requires_auth() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await client.get("/api/v1/cart")
    assert r.status_code == 401


@pytest.mark.asyncio
async def test_cart_rejects_other_users_vehicle() -> None:
    w = await _world()
    async with SessionLocal() as db:
        other = User(
            email=f"cart-other-{uuid.uuid4().hex[:8]}@example.com",
            display_name="Other",
            hashed_password=hash_password("hunter22"),
            max_vehicles=3,
        )
        db.add(other)
        await db.commit()
        await db.refresh(other)
        other_token = create_access_token(other.id)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await client.post(
            "/api/v1/cart/items",
            headers={"Authorization": f"Bearer {other_token}"},
            json={
                "vehicle_id": w["vehicle_id"],
                "product_id": "x",
                "product_name": "X",
                "price": 1.0,
                "quantity": 1,
            },
        )
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_fitment_lookup_endpoints() -> None:
    """Fitment API (AUT-2047) is the fitment-lookup half of AUT-2106."""
    w = await _world()
    headers = {"Authorization": f"Bearer {w['token']}"}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # GET /vin
        r = await client.get("/api/v1/fitment/vin", params={"vin": "1HGCM82633A004352"})
        assert r.status_code == 200
        body = r.json()
        assert body["source"] == "vin"
        assert body["make"] == "Honda"
        assert body["year"] == 2003

        # GET /plate
        r = await client.get("/api/v1/fitment/plate", params={"plate": "TCRWN123", "state": "VIC"})
        assert r.status_code == 200
        body = r.json()
        assert body["source"] == "plate"
        assert body["make"] == "Toyota"
        assert body["model"] == "Crown"

        # POST /lookup unified (requires caller auth)
        r = await client.post(
            "/api/v1/fitment/lookup",
            headers=headers,
            json={"vin": "1HGCM82633A004352", "plate": "TCRWN123", "state": "VIC"},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["count"] == 2 if False else body["metadata"]["count"] == 2
        assert {x["source"] for x in body["results"]} == {"vin", "plate"}
        assert body["primary"] is not None

        # unauthenticated POST /lookup is rejected
        r = await client.post(
            "/api/v1/fitment/lookup",
            json={"vin": "1HGCM82633A004352", "plate": "TCRWN123", "state": "VIC"},
        )
        assert r.status_code == 401

        # invalid vin returns 422 from validation (min_length 5) or structured error
        r = await client.get("/api/v1/fitment/vin", params={"vin": "!!"})
        # too short -> 422 by FastAPI validation
        assert r.status_code == 422
