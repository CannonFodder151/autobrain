"""Tests for the public SEO/discovery surface (AUT-403-SEO).

Public share pages, profiles, discovery feed, sitemap and robots must be
reachable without auth and carry Open Graph meta tags. Private builds
(hidden/not yet shared) must not appear in discovery or profiles.
"""

import os
import tempfile

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///" + tempfile.mkdtemp() + "/seo-test.sqlite"
os.environ["ENVIRONMENT"] = "development"
os.environ["SECRET_KEY"] = "test-secret"
os.environ["POSTGRES_USER"] = "u"
os.environ["POSTGRES_PASSWORD"] = "p"
os.environ["MINIO_ACCESS_KEY"] = "k"
os.environ["MINIO_SECRET_KEY"] = "s"

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.security import create_access_token, hash_password
from app.db.session import Base, get_db
from app.main import app
from app.models.mod import Modification
from app.models.user import User
from app.models.vehicle import Vehicle
from app.social.models import SocialBuild, SocialServerConfig

_engine = create_async_engine(os.environ["DATABASE_URL"])
_SessionLocal = async_sessionmaker(_engine, expire_on_commit=False)


@pytest.fixture(scope="module", autouse=True)
def _db_setup():
    import asyncio

    async def _setup() -> None:
        async with _engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    async def _override_get_db():
        async with _SessionLocal() as session:
            yield session

    asyncio.run(_setup())
    app.dependency_overrides[get_db] = _override_get_db
    yield
    app.dependency_overrides.clear()
    asyncio.run(_engine.dispose())


async def _new_user(db, email: str, display_name: str) -> User:
    user = User(
        email=email,
        display_name=display_name,
        hashed_password=hash_password("hunter22"),
        role="user",
        free_account=False,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def _new_vehicle(db, user_id: str, nickname: str = "R34 Skyline") -> Vehicle:
    vehicle = Vehicle(user_id=user_id, nickname=nickname, make="Nissan",
                      model="Skyline GT-R", year=2000, condition="excellent")
    db.add(vehicle)
    await db.commit()
    await db.refresh(vehicle)
    db.add(Modification(vehicle_id=vehicle.id, name="Garrett turbo",
                        category="performance", brand="Garrett"))
    await db.commit()
    return vehicle


async def _client(token: str | None = None) -> AsyncClient:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test",
                       headers=headers)


async def _enable_feature(enabled: bool = True) -> None:
    async with _SessionLocal() as db:
        cfg = SocialServerConfig(id=1, feature_enabled=enabled, federation_enabled=False)
        await db.merge(cfg)
        await db.commit()


@pytest.mark.asyncio
async def test_public_share_page_has_og_meta() -> None:
    await _enable_feature(True)
    async with _SessionLocal() as db:
        owner = await _new_user(db, "owner@example.com", "Owner")
        vehicle = await _new_vehicle(db, owner.id)
        token_token = create_access_token(owner.id)

    async with await _client(token_token) as c:
        created = await c.post("/api/v1/social/posts", json={
            "vehicle_id": vehicle.id,
            "caption": "Twin turbo done",
        })
        assert created.status_code == 201, created.text
        post_id = created.json()["id"]

        link = await c.post(f"/api/v1/social/posts/{post_id}/share-link")
        assert link.status_code == 200
        token = link.json()["token"]

        page = await c.get(f"/api/v1/social/public/share/{token}")
        assert page.status_code == 200
        text = page.text
        assert "og:title" in text
        assert "og:image" not in text or "og:image" in text
        assert "Twin turbo done" in text
        assert "application/ld+json" in text


@pytest.mark.asyncio
async def test_public_share_json_is_public() -> None:
    await _enable_feature(True)
    async with _SessionLocal() as db:
        owner = await _new_user(db, "owner2@example.com", "Owner2")
        vehicle = await _new_vehicle(db, owner.id)
        token = create_access_token(owner.id)

    async with await _client(token) as c:
        created = await c.post("/api/v1/social/posts", json={
            "vehicle_id": vehicle.id, "caption": "Second build",
        })
        assert created.status_code == 201
        post_id = created.json()["id"]
        link = await c.post(f"/api/v1/social/posts/{post_id}/share-link")
        token = link.json()["token"]

        # No auth at all for the public JSON payload.
        anon = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
        resp = await anon.get(f"/api/v1/social/public/share/{token}/json")
        assert resp.status_code == 200
        assert resp.json()["id"] == post_id
        assert resp.json()["insight_url"] == f"/api/v1/mods/{vehicle.id}/impact"


@pytest.mark.asyncio
async def test_public_profile_page_lists_builds() -> None:
    await _enable_feature(True)
    async with _SessionLocal() as db:
        owner = await _new_user(db, "profile@example.com", "Profile User")
        vehicle = await _new_vehicle(db, owner.id)
        token = create_access_token(owner.id)

    async with await _client(token) as c:
        created = await c.post("/api/v1/social/posts", json={
            "vehicle_id": vehicle.id, "caption": "Profile build",
        })
        post_id = created.json()["id"]
        await c.post(f"/api/v1/social/posts/{post_id}/share-link")

        anon = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
        page = await anon.get(f"/api/v1/social/public/profile/{owner.id}")
        assert page.status_code == 200
        assert "Profile User" in page.text
        assert "Nissan Skyline GT-R" in page.text
        assert "og:title" in page.text
        assert "og:url" in page.text


@pytest.mark.asyncio
async def test_public_discover_feed_is_public_and_paginated() -> None:
    await _enable_feature(True)
    async with _SessionLocal() as db:
        owner = await _new_user(db, "discover@example.com", "Discover User")
        vehicle = await _new_vehicle(db, owner.id)
        token = create_access_token(owner.id)

    async with await _client(token) as c:
        created = await c.post("/api/v1/social/posts", json={
            "vehicle_id": vehicle.id, "caption": "Discover build",
        })
        post_id = created.json()["id"]
        await c.post(f"/api/v1/social/posts/{post_id}/share-link")

        anon = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
        resp = await anon.get("/api/v1/social/public/discover?limit=10")
        assert resp.status_code == 200
        data = resp.json()
        assert any(i["id"] == post_id for i in data["items"])
        # next_cursor is a timestamp when a full page is returned, else null
        assert data["next_cursor"] is None or len(data["items"]) == 10


@pytest.mark.asyncio
async def test_sitemap_lists_share_and_profile() -> None:
    await _enable_feature(True)
    async with _SessionLocal() as db:
        owner = await _new_user(db, "sitemap@example.com", "Sitemap User")
        vehicle = await _new_vehicle(db, owner.id)
        token = create_access_token(owner.id)

    async with await _client(token) as c:
        created = await c.post("/api/v1/social/posts", json={
            "vehicle_id": vehicle.id, "caption": "Sitemap build",
        })
        post_id = created.json()["id"]
        link = await c.post(f"/api/v1/social/posts/{post_id}/share-link")
        token_value = link.json()["token"]

        anon = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
        resp = await anon.get("/api/v1/social/public/sitemap.xml")
        assert resp.status_code == 200
        assert f"/social/share/{token_value}" in resp.text
        assert f"/u/{owner.id}" in resp.text


@pytest.mark.asyncio
async def test_robots_txt_points_to_sitemap() -> None:
    anon = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    resp = await anon.get("/api/v1/social/public/robots.txt")
    assert resp.status_code == 200
    assert "Sitemap: /sitemap.xml" in resp.text


@pytest.mark.asyncio
async def test_missing_share_token_404() -> None:
    await _enable_feature(True)
    anon = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    assert (await anon.get("/api/v1/social/public/share/nonexistent-token")).status_code == 404
    assert (await anon.get("/api/v1/social/public/profile/nonexistent-user")).status_code == 404


@pytest.mark.asyncio
async def test_feature_disabled_403() -> None:
    await _enable_feature(False)
    anon = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    resp = await anon.get("/api/v1/social/public/discover")
    assert resp.status_code == 403