"""Tests for AUT-501 My Builds: GET /social/my-posts and PATCH /social/posts/{id}.

Runs offline: own sqlite engine + dependency overrides; federation and MinIO
calls are stubbed.  Run: cd backend && python3 -m pytest tests/test_social_my_builds.py -q
"""

import os
import types

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ.setdefault("ENVIRONMENT", "development")

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.api import deps
from app.api.v1 import social as social_api
from app.db.session import Base, get_db
from app.social import federation
from app.social import models as sm
from app.social.rate_limit import _window

ALICE = types.SimpleNamespace(id="alice", display_name="Alice", free_account=False, role="user")
BOB = types.SimpleNamespace(id="bob", display_name="Bob", free_account=False, role="user")


@pytest_asyncio.fixture(scope="module")
async def db_env():
    engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with maker() as s:
        s.add(sm.SocialServerConfig(
            id=1, feature_enabled=True, federation_enabled=False,
            server_name="Server A",
        ))
        await s.commit()
    yield maker, engine
    await engine.dispose()


@pytest_asyncio.fixture
async def env(db_env, monkeypatch):
    maker, _ = db_env
    app = FastAPI()
    app.include_router(social_api.router)

    async def _override_get_db():
        async with maker() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[deps.require_premium] = lambda: ALICE
    app.dependency_overrides[deps.require_premium_write] = lambda: ALICE
    app.dependency_overrides[social_api.require_social_feature] = lambda: None
    _window._hits.clear()

    async def _noop(*a, **k):
        return None

    monkeypatch.setattr(federation, "push_outbox", _noop)
    monkeypatch.setattr(federation, "push_event", _noop)
    monkeypatch.setattr(federation, "pull_inbox", lambda cfg: [])
    monkeypatch.setattr(federation, "pull_events", lambda cfg, after: {"events": [], "next_cursor": 0})

    async with maker() as session:
        await session.execute(sm.SocialBuild.__table__.delete())
        await session.execute(sm.SocialComment.__table__.delete())
        await session.execute(sm.SocialLike.__table__.delete())
        await session.execute(sm.SocialPhoto.__table__.delete())
        await session.execute(sm.SocialShareScope.__table__.delete())
        await session.commit()

    yield app, maker


async def _seed(maker, *, owner_id=None, caption="original", origin="local",
               remote_build_id=None):
    async with maker() as s:
        build = sm.SocialBuild(
            author_user_id=owner_id,
            author_display_name="Alice",
            title="Camry build",
            caption=caption,
            origin=origin,
            remote_build_id=remote_build_id,
            snapshot_json='{"specs":{"make":"Toyota","model":"Camry"},"mods":[],"photo_keys":[]}',
        )
        s.add(build)
        await s.commit()
        return build.id


@pytest.mark.asyncio
async def test_my_posts_returns_only_callers_builds(env):
    app, maker = env
    mine = await _seed(maker, owner_id="alice", caption="mine")
    await _seed(maker, owner_id="bob", caption="bobs")
    await _seed(maker, origin="remote", remote_build_id="r1")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        r = await c.get("/social/my-posts")
    assert r.status_code == 200
    items = r.json()["items"]
    ids = {i["id"] for i in items}
    assert ids == {mine}
    assert items[0]["caption"] == "mine"


@pytest.mark.asyncio
async def test_my_posts_includes_hidden_for_author(env):
    # Hidden builds stay visible to their author so they can republish them
    # from My Builds (AUT-2155). They must not appear in the public feed.
    app, maker = env
    async with maker() as s:
        build = sm.SocialBuild(
            author_user_id="alice", author_display_name="Alice",
            title="Hidden", caption="gone", origin="local", status="hidden",
            snapshot_json='{}',
        )
        s.add(build)
        await s.commit()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        mine = await c.get("/social/my-posts")
        feed = await c.get("/social/feed")
    hidden_id = build.id
    assert [i["id"] for i in mine.json()["items"]] == [hidden_id]
    assert mine.json()["items"][0]["status"] == "hidden"
    assert hidden_id not in {i["id"] for i in feed.json()["items"]}


@pytest.mark.asyncio
async def test_update_caption_owner_ok(env):
    app, maker = env
    post_id = await _seed(maker, owner_id="alice")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        r = await c.patch(f"/social/posts/{post_id}", json={"caption": "updated caption"})
    assert r.status_code == 200
    assert r.json()["caption"] == "updated caption"


@pytest.mark.asyncio
async def test_update_caption_clears_to_null(env):
    app, maker = env
    post_id = await _seed(maker, owner_id="alice")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        r = await c.patch(f"/social/posts/{post_id}", json={"caption": None})
    assert r.status_code == 200
    assert r.json()["caption"] is None


@pytest.mark.asyncio
async def test_update_caption_non_owner_404(env):
    app, maker = env
    post_id = await _seed(maker, owner_id="bob")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        r = await c.patch(f"/social/posts/{post_id}", json={"caption": "hijack"})
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_update_missing_post_404(env):
    app, _ = env
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        r = await c.patch("/social/posts/nope", json={"caption": "x"})
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_author_can_hide_and_republish_own_build(env):
    # AUT-2155: author unpublishes (hidden), edits it while hidden, then
    # republishes; hidden builds leave the public feed and return on republish.
    app, maker = env
    post_id = await _seed(maker, owner_id="alice")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        hidden = await c.patch(f"/social/posts/{post_id}", json={"status": "hidden"})
        assert hidden.status_code == 200
        assert hidden.json()["status"] == "hidden"
        # Editable while hidden (author).
        edited = await c.patch(f"/social/posts/{post_id}", json={"caption": "still mine"})
        assert edited.status_code == 200
        assert edited.json()["caption"] == "still mine"
        # Public read of a hidden build 404s; feed excludes it.
        assert (await c.get(f"/social/posts/{post_id}")).status_code == 404
        feed_ids = {i["id"] for i in (await c.get("/social/feed")).json()["items"]}
        assert post_id not in feed_ids
        # Republish → back in the feed.
        pub = await c.patch(f"/social/posts/{post_id}", json={"status": "published"})
        assert pub.status_code == 200
        assert pub.json()["status"] == "published"
        feed_ids = {i["id"] for i in (await c.get("/social/feed")).json()["items"]}
        assert post_id in feed_ids


@pytest.mark.asyncio
async def test_status_toggle_non_owner_cannot_change(env):
    app, maker = env
    post_id = await _seed(maker, owner_id="bob")  # ALICE is the caller override
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        r = await c.patch(f"/social/posts/{post_id}", json={"status": "hidden"})
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_invalid_status_400(env):
    app, maker = env
    post_id = await _seed(maker, owner_id="alice")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        r = await c.patch(f"/social/posts/{post_id}", json={"status": "archived"})
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_author_can_delete_hidden_build(env):
    # AUT-2155: unshare (delete) works for a hidden build the author owns,
    # so My Builds -> Unshare keeps working after a publish toggle.
    app, maker = env
    post_id = await _seed(maker, owner_id="alice")
    async with maker() as s:
        build = await s.get(sm.SocialBuild, post_id)
        build.status = "hidden"
        await s.commit()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        r = await c.delete(f"/social/posts/{post_id}")
    assert r.status_code == 204
    async with maker() as s:
        assert await s.get(sm.SocialBuild, post_id) is None
