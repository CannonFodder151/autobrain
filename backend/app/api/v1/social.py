"""Community Garage social routes (AUT-294 rev 7, AUT-332).

Feature gate: every route 403s with "Disabled by your admin" when the feature
toggle is off, and requires premium entitlement (rev 4). Federation off = the
feed still works, local builds only.
"""

import html as _html
import json
import secrets
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import HTMLResponse, PlainTextResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, desc, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_premium, require_premium_write
from app.core.logging import get_logger
from app.db.session import get_db
from app.models.user import User
from app.models.vehicle import Vehicle
from app.services.events import add_event
from app.services.ownership import get_accessible_vehicle
from app.social import federation
from app.social.federation import FederationUnavailable
from app.social.media import MAX_UPLOAD_BYTES, MediaError, read_upload, signed_url, upload_photo
from app.social.rate_limit import social_rate_limit, social_user_rate_limit
from app.social.models import (
    SocialBuild,
    SocialBuildFlag,
    SocialComment,
    SocialLike,
    SocialPhoto,
    SocialRemoteTombstone,
    SocialShareScope,
    get_server_config,
)
from app.social.snapshot import build_snapshot, dumps, loads

logger = get_logger(__name__)

_INBOX_SYNC_TTL_SECONDS = 60


async def require_social_feature(db: AsyncSession = Depends(get_db)) -> None:
    cfg = await get_server_config(db)
    if not cfg.feature_enabled:
        raise HTTPException(status_code=403, detail="Disabled by your admin")


router = APIRouter(
    prefix="/social",
    tags=["social"],
    dependencies=[Depends(require_social_feature)],
)


class ShareScopeIn(BaseModel):
    allow_photos: bool = True
    allow_specs: bool = True
    allow_mods: bool = True
    allow_odometer: bool = False
    allow_notes: bool = False


class PostCreate(BaseModel):
    vehicle_id: str = Field(min_length=1, max_length=36)
    title: str | None = Field(default=None, max_length=200)
    caption: str | None = Field(default=None, max_length=1000)
    share_scope: ShareScopeIn = ShareScopeIn()
    photo_ids: list[str] = Field(default_factory=list, max_length=15)


class CommentIn(BaseModel):
    body: str = Field(min_length=1, max_length=1000)


class ReportIn(BaseModel):
    reason: str = Field(min_length=1, max_length=200)


class PostUpdate(BaseModel):
    """Full build edit (AUT-675): title, caption, photo order/swap and scope.

    Omitted fields stay unchanged; pass `null` or an empty string to clear.
    """
    title: str | None = Field(default=None, max_length=200)
    caption: str | None = Field(default=None, max_length=1000)
    photo_ids: list[str] | None = Field(default=None, max_length=12)
    share_scope: ShareScopeIn | None = None


class FlagIn(BaseModel):
    reason: str = Field(min_length=1, max_length=200)


def _plaintext(value: str) -> str:
    """Strip control characters so stored reasons never carry markup or raw
    control codes (mirror of the issues-blog helper)."""
    return "".join(c for c in value if c >= " " or c in "\n\t")


async def _like_count(db: AsyncSession, build_id: str) -> int:
    return (await db.scalar(
        select(func.count()).select_from(SocialLike).where(SocialLike.build_id == build_id)
    )) or 0


async def _comment_count(db: AsyncSession, build_id: str) -> int:
    return (await db.scalar(
        select(func.count()).select_from(SocialComment).where(SocialComment.build_id == build_id)
    )) or 0


async def _serialize(db: AsyncSession, build: SocialBuild, viewer: User | None) -> dict:
    snapshot = loads(build.snapshot_json)
    photo_keys = list(snapshot.get("photo_keys", []))
    photo_ids: list[str] = []
    scope = await db.scalar(
        select(SocialShareScope).where(SocialShareScope.build_id == build.id)
    )
    share_scope = {
        "allow_photos": scope.allow_photos if scope else True,
        "allow_specs": scope.allow_specs if scope else True,
        "allow_mods": scope.allow_mods if scope else True,
        "allow_odometer": scope.allow_odometer if scope else False,
        "allow_notes": scope.allow_notes if scope else False,
    }
    if build.origin in ("local", "demo") and build.vehicle_id:
        vehicle = await db.get(Vehicle, build.vehicle_id)
        if vehicle:
            photos = list(await db.scalars(
                select(SocialPhoto).where(SocialPhoto.build_id == build.id).order_by(SocialPhoto.position, SocialPhoto.created_at)
            ))
            snapshot = await build_snapshot(db, vehicle, scope, [p.file_key for p in photos])
            photo_keys = list(snapshot.get("photo_keys", []))
            photo_ids = [p.id for p in photos]
    photos: list[str] = []
    for key in photo_keys:
        try:
            photos.append(await signed_url(key))
        except Exception:
            continue
    liked = viewer is not None and (
        await db.scalar(
            select(SocialLike).where(
                SocialLike.build_id == build.id,
                SocialLike.author_user_id == viewer.id,
            )
        )
    ) is not None
    is_author = viewer is not None and build.author_user_id is not None and viewer.id == build.author_user_id
    return {
        "id": build.id,
        "title": build.title,
        "caption": build.caption,
        "author_display_name": build.remote_author_display_name or build.author_display_name,
        "server_name": build.server_name,
        "origin": build.origin,
        "snapshot": snapshot,
        "photos": photos,
        "photo_ids": photo_ids if is_author else [],
        "share_scope": share_scope,
        "like_count": await _like_count(db, build.id),
        "liked_by_me": liked,
        "comment_count": await _comment_count(db, build.id),
        "created_at": build.created_at.isoformat(),
    }


async def _get_published(db: AsyncSession, build_id: str) -> SocialBuild:
    build = await db.get(SocialBuild, build_id)
    if not build or build.status != "published":
        raise HTTPException(status_code=404, detail="Post not found")
    return build


async def _purge_build(db: AsyncSession, build: SocialBuild) -> None:
    """Hard-delete a build + children (photos released, comments/likes/scope
    removed). Bulk deletes run immediately so the parent DELETE never hits an
    FK (AUT-703, AUT-762)."""
    await db.execute(
        update(SocialPhoto)
        .where(SocialPhoto.build_id == build.id)
        .values(build_id=None)
    )
    await db.execute(delete(SocialComment).where(SocialComment.build_id == build.id))
    await db.execute(delete(SocialLike).where(SocialLike.build_id == build.id))
    await db.execute(delete(SocialShareScope).where(SocialShareScope.build_id == build.id))
    await db.delete(build)


async def _tombstone_removed_build(db: AsyncSession, build: SocialBuild) -> None:
    """Record a durable removal so a later federation sync cannot re-add a
    deleted build to the feed while the hub still routes its post event.

    Remote copies tombstone their `remote_build_id` (AUT-910); local builds
    tombstone their own id — the routed key for origin-created builds — so an
    author/admin delete of a local post stays gone from its origin feed
    (AUT-997). Requires an active hub registration, else the tombstone is
    unnecessary and would linger.
    """
    if build.origin == "remote" and build.remote_build_id:
        await db.merge(SocialRemoteTombstone(remote_build_id=build.remote_build_id))
        return
    if build.origin != "local":
        return
    cfg = await get_server_config(db)
    if cfg.federation_enabled and cfg.hub_status in ("registered", "pending") and cfg.hub_server_id:
        await db.merge(SocialRemoteTombstone(remote_build_id=build.id))


async def _sync_federation(db: AsyncSession) -> None:
    """Pull remote builds + like/comment events from the hub when due.

    Errors never break the feed. Events (comment/like) are applied to the
    matching local copy (AUT-462 FD-1); remote builds keep their author and
    caption metadata (FD-2).
    """
    cfg = await get_server_config(db)
    if not cfg.federation_enabled or cfg.hub_status not in ("registered", "pending") or not cfg.hub_server_id:
        return
    # AUT-731: a `pending` registration can only federate once the hub operator
    # approves it (AUT-525). Poll the hub's public status endpoint so the
    # server self-heals into `registered` without a manual re-register.
    if cfg.hub_status == "pending":
        try:
            info = await federation.get_server_status(cfg)
        except FederationUnavailable as exc:
            logger.warning("social_federation_status_check_failed", error=str(exc))
            return
        if info.get("status") in ("approved", "registered"):
            cfg.hub_status = "registered"
            await db.flush()
        else:
            return
    last_sync = cfg.last_inbox_sync
    if last_sync is not None:
        if last_sync.tzinfo is None:  # sqlite stores tz-aware columns as naive
            last_sync = last_sync.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) - last_sync < timedelta(seconds=_INBOX_SYNC_TTL_SECONDS):
            return
    try:
        remote_builds = await federation.pull_inbox(cfg)
        event_data = await federation.pull_events(cfg, cfg.last_event_sync or 0)
    except FederationUnavailable as exc:
        logger.warning("social_federation_sync_failed", error=str(exc))
        return
    events = event_data.get("events", []) if isinstance(event_data, dict) else []
    # Two passes because the inbox is a full snapshot of builds routed here.
    # Pass 1: collect routed remote ids (federated issue posts handled inline).
    routed: dict[str, tuple[dict, dict]] = {}
    for item in remote_builds:
        if not isinstance(item, dict):
            continue
        build = item.get("build") or item
        if not isinstance(build, dict):
            continue
        if build.get("type") == "issue":
            # Federated Issues Blog posts (AUT-756) live in the blog list, not
            # the build feed. Lazy import avoids the issues->social import cycle.
            from app.api.v1.issues import pull_remote_issue

            await pull_remote_issue(db, item, build)
            continue
        rid = build.get("remote_build_id") or build.get("build_id")
        if rid:
            routed[str(rid)] = (item, build)
    # AUT-910: admin-removed federated copies must not resurrect. The hub keeps
    # routing the removed build's post event, so the next sync would re-add the
    # copy; a tombstone blocks that. A tombstone whose build is no longer
    # routed is safe to prune, keeping the table bounded. Skip pruning when the
    # snapshot is empty so a transient hub gap cannot wipe every tombstone.
    tombstoned: set[str] = set(await db.scalars(select(SocialRemoteTombstone.remote_build_id)))
    if routed:
        for rid in tombstoned - routed.keys():
            await db.delete(await db.get(SocialRemoteTombstone, rid))
    existing: set[str] = set(await db.scalars(
        select(SocialBuild.remote_build_id).where(
            SocialBuild.remote_build_id.in_(routed.keys())
        )
    ))
    for rid, (item, build) in routed.items():
        if rid in tombstoned or rid in existing:
            continue
        db.add(SocialBuild(
            author_display_name=build.get("author_display_name", "Unknown"),
            remote_author_display_name=build.get("author_display_name"),
            server_name=build.get("server_name"),
            title=build.get("title", "Untitled build"),
            caption=build.get("caption"),
            origin="remote",
            remote_build_id=rid,
            remote_server_id=item.get("origin_server") or build.get("server_id"),
            snapshot_json=dumps(build.get("snapshot") or {}),
        ))
    for event in events:
        await _apply_event(db, event)
    cfg.last_inbox_sync = datetime.now(timezone.utc)
    if event_data:
        cursor = event_data.get("next_cursor")
        if cursor is not None:
            try:
                cfg.last_event_sync = int(cursor)
            except (TypeError, ValueError):
                logger.warning("social_event_cursor_invalid", cursor=cursor)
    await db.flush()


async def _apply_event(db: AsyncSession, event: dict) -> None:
    """Apply a federated comment/like/remove event to the matching local copy."""
    if not isinstance(event, dict):
        return
    if event.get("event_type") == "remove":
        # Takedown (AUT-902): delete the local copy of a post the origin (or
        # hub operator) removed. Issue blog posts are routed to their handler.
        payload = event.get("payload") or {}
        if not isinstance(payload, dict):
            return
        build_id = payload.get("build_id")
        if not build_id:
            return
        if payload.get("post_type") == "issue":
            from app.api.v1.issues import apply_issue_event

            await apply_issue_event(db, event)
            return
        build = await db.get(SocialBuild, str(build_id))
        if not build:
            build = await db.scalar(
                select(SocialBuild).where(SocialBuild.remote_build_id == str(build_id))
            )
        if not build or build.status != "published":
            return
        # Defense-in-depth (AUT-907): only purge federated copies. A locally
        # hosted build is removed only through its own server's delete/sharing
        # actions (which call the hub's origin-verified /v1/remove) — a hub
        # relayed `remove` must never be able to take down a peer's local post.
        if build.origin == "local":
            return
        await _purge_build(db, build)
        await db.flush()
        return
    if event.get("event_type") not in ("comment", "like"):
        return
    payload = event.get("payload") or {}
    if not isinstance(payload, dict):
        return
    if payload.get("post_type") == "issue":
        # Federated Issues Blog comment/answer event (AUT-756).
        from app.api.v1.issues import apply_issue_event

        await apply_issue_event(db, event)
        return
    build_id = payload.get("build_id")
    if not build_id:
        return
    build = await db.get(SocialBuild, build_id)
    if not build:
        build = await db.scalar(
            select(SocialBuild).where(SocialBuild.remote_build_id == str(build_id))
        )
    if not build or build.status != "published":
        return
    author = payload.get("author_display_name") or "Unknown"
    server = payload.get("server_name")
    if event["event_type"] == "comment":
        db.add(SocialComment(
            build_id=build.id,
            author_display_name=author,
            server_name=server,
            body=payload.get("body", ""),
        ))
        return
    # like: delete-then-(maybe)-insert keeps toggles idempotent per remote author.
    liked = bool(payload.get("liked"))
    like = await db.scalar(select(SocialLike).where(
        SocialLike.build_id == build.id,
        SocialLike.author_display_name == author,
        SocialLike.server_name == server,
    ))
    if liked and like is None:
        db.add(SocialLike(
            build_id=build.id,
            author_display_name=author,
            server_name=server,
        ))
    elif not liked and like is not None:
        await db.delete(like)


async def _push_outbox_safe(cfg, build: SocialBuild, snapshot: dict, photo_keys: list[str]) -> None:
    """Push a local build (metadata + photos) so remote copies keep author info."""
    try:
        await federation.push_outbox(cfg, build.id, {
            "build_id": build.id,
            "title": snapshot.get("title"),
            "caption": build.caption,
            "author_display_name": build.author_display_name,
            "server_name": build.server_name or cfg.server_name,
            "snapshot": snapshot,
            "photo_urls": [await signed_url(k) for k in photo_keys],
        })
    except (FederationUnavailable, Exception) as exc:
        logger.warning("social_outbox_push_failed", build_id=build.id, error=str(exc))


@router.get("/feed")
async def feed(
    limit: int = Query(default=20, ge=1, le=100),
    q: str | None = Query(default=None, max_length=120),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_premium),
    _rl: None = Depends(social_rate_limit(24)),
) -> dict:
    await _sync_federation(db)
    await db.commit()
    stmt = select(SocialBuild).where(SocialBuild.status == "published")
    if q and q.strip():
        needle = f"%{q.strip()}%"
        stmt = stmt.where(
            SocialBuild.title.ilike(needle)
            | SocialBuild.caption.ilike(needle)
            | SocialBuild.author_display_name.ilike(needle)
            | SocialBuild.server_name.ilike(needle)
        )
    rows = await db.scalars(
        stmt.order_by(SocialBuild.created_at.desc()).limit(limit)
    )
    return {"items": [await _serialize(db, b, user) for b in rows]}


@router.get("/my-posts")
async def my_posts(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_premium),
    _rl: None = Depends(social_rate_limit(24)),
) -> dict:
    """The caller's own builds (My Builds tab, AUT-501). Local-only; remote
    copies have no local author."""
    rows = await db.scalars(
        select(SocialBuild)
        .where(
            SocialBuild.status == "published",
            SocialBuild.author_user_id == user.id,
        )
        .order_by(SocialBuild.created_at.desc())
        .limit(200)
    )
    return {"items": [await _serialize(db, b, user) for b in rows]}


@router.post("/posts", status_code=201)
async def create_post(
    payload: PostCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_premium_write),
    _rl: None = Depends(social_rate_limit(10)),
) -> dict:
    vehicle = await get_accessible_vehicle(db, payload.vehicle_id, user)
    scope = SocialShareScope(**payload.share_scope.model_dump())
    photo_keys: list[str] = []
    photos: list[SocialPhoto] = []
    if payload.photo_ids:
        photos = list(await db.scalars(
            select(SocialPhoto).where(
                SocialPhoto.id.in_(payload.photo_ids),
                SocialPhoto.uploader_user_id == user.id,
                SocialPhoto.build_id.is_(None),
                SocialPhoto.issue_id.is_(None),
            )
        ))
        photo_keys = [p.file_key for p in photos]
    snapshot = await build_snapshot(db, vehicle, scope, photo_keys)
    cfg = await get_server_config(db)
    build = SocialBuild(
        vehicle_id=vehicle.id,
        author_user_id=user.id,
        author_display_name=user.display_name,
        server_name=cfg.server_name,
        title=payload.title.strip() if payload.title and payload.title.strip() else snapshot["title"],
        caption=payload.caption,
        origin="local",
        snapshot_json=dumps(snapshot),
    )
    db.add(build)
    await db.flush()
    scope.build_id = build.id
    db.add(scope)
    for photo in photos:
        photo.build_id = build.id
    if build.origin == "local":
        await add_event(
            db, vehicle.id, "mod", f"Shared build: {build.title}",
            date.today(), None, None, build.id,
        )
    await db.commit()
    if build.origin == "local" and cfg.federation_enabled and cfg.hub_status == "registered":
        await _push_outbox_safe(cfg, build, snapshot, photo_keys)
    return await _serialize(db, build, user)


@router.get("/posts/{post_id}")
async def get_post(
    post_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_premium),
) -> dict:
    build = await _get_published(db, post_id)
    return await _serialize(db, build, user)


@router.patch("/posts/{post_id}")
async def update_post(
    post_id: str,
    payload: PostUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_premium_write),
    _rl: None = Depends(social_rate_limit(10)),
) -> dict:
    """Edit a build (AUT-675): name/title, caption, photo reorder/upload/remove
    and share scope. Ownership check matches delete: 404 for non-owners so
    posts cannot be probed (PW-8)."""
    build = await _get_published(db, post_id)
    if build.author_user_id != user.id:
        raise HTTPException(status_code=404, detail="Post not found")
    if build.origin == "remote":
        raise HTTPException(
            status_code=400, detail="Remote builds can only be edited on their origin server"
        )
    fields = payload.model_fields_set
    if "title" in fields:
        build.title = payload.title.strip() if payload.title and payload.title.strip() else build.title
    if "caption" in fields:
        build.caption = payload.caption or None
    scope = await db.scalar(
        select(SocialShareScope).where(SocialShareScope.build_id == build.id)
    )
    if "share_scope" in fields and payload.share_scope is not None:
        if scope is None:
            scope = SocialShareScope(
                build_id=build.id, **payload.share_scope.model_dump())
            db.add(scope)
        else:
            for key, value in payload.share_scope.model_dump().items():
                setattr(scope, key, value)
    if "photo_ids" in fields and payload.photo_ids is not None:
        if len(payload.photo_ids) > 12 or len(set(payload.photo_ids)) != len(payload.photo_ids):
            raise HTTPException(status_code=400, detail="Invalid photo list")
        photos = list(await db.scalars(
            select(SocialPhoto).where(
                SocialPhoto.id.in_(payload.photo_ids),
                SocialPhoto.uploader_user_id == user.id,
                SocialPhoto.issue_id.is_(None),
                or_(SocialPhoto.build_id.is_(None), SocialPhoto.build_id == build.id),
            )
        ))
        by_id = {p.id: p for p in photos}
        if len(by_id) != len(payload.photo_ids):
            raise HTTPException(
                status_code=400, detail="Some photos could not be used")
        keep = set(payload.photo_ids)
        current = list(await db.scalars(
            select(SocialPhoto).where(SocialPhoto.build_id == build.id)))
        for photo in current:
            if photo.id not in keep:
                photo.build_id = None  # back to the user's unassigned pool
        for position, photo_id in enumerate(payload.photo_ids):
            photo = by_id[photo_id]
            photo.build_id = build.id
            photo.position = position
    snapshot = None
    photo_keys = []
    if build.vehicle_id:
        vehicle = await db.get(Vehicle, build.vehicle_id)
        if vehicle:
            photos = list(await db.scalars(
                select(SocialPhoto).where(SocialPhoto.build_id == build.id).order_by(SocialPhoto.position, SocialPhoto.created_at)
            ))
            snapshot = await build_snapshot(db, vehicle, scope, [p.file_key for p in photos])
            build.snapshot_json = dumps(snapshot)
            photo_keys = [p.file_key for p in photos]
    cfg = await get_server_config(db)
    await db.commit()
    if build.origin == "local" and cfg.federation_enabled and cfg.hub_status == "registered":
        await _push_outbox_safe(cfg, build, snapshot, photo_keys)
    return await _serialize(db, build, user)


@router.post("/posts/{post_id}/comments", status_code=201)
async def add_comment(
    post_id: str,
    payload: CommentIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_premium_write),
    _rl: None = Depends(social_rate_limit(15)),
) -> dict:
    build = await _get_published(db, post_id)
    cfg = await get_server_config(db)
    comment = SocialComment(
        build_id=build.id,
        author_user_id=user.id,
        author_display_name=user.display_name,
        server_name=cfg.server_name,
        body=payload.body,
    )
    db.add(comment)
    await db.commit()
    await _push_event_safe(db, build, "comment", {
        "body": payload.body,
        "author_display_name": user.display_name,
        "server_name": cfg.server_name,
    })
    return {
        "id": comment.id,
        "build_id": build.id,
        "author_display_name": comment.author_display_name,
        "body": comment.body,
        "created_at": comment.created_at.isoformat(),
    }


@router.get("/posts/{post_id}/comments")
async def list_comments(
    post_id: str,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_premium),
) -> dict:
    build = await _get_published(db, post_id)
    rows = await db.scalars(
        select(SocialComment).where(SocialComment.build_id == build.id).order_by(SocialComment.created_at)
    )
    return {
        "items": [
            {
                "id": c.id,
                "author_display_name": c.author_display_name,
                "server_name": c.server_name,
                "body": c.body,
                "created_at": c.created_at.isoformat(),
            }
            for c in rows
        ]
    }


@router.post("/posts/{post_id}/likes")
async def toggle_like(
    post_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_premium_write),
    _rl: None = Depends(social_rate_limit(20)),
) -> dict:
    build = await _get_published(db, post_id)
    cfg = await get_server_config(db)
    existing = await db.scalar(
        select(SocialLike).where(
            SocialLike.build_id == build.id,
            SocialLike.author_user_id == user.id,
        )
    )
    if existing:
        await db.delete(existing)
        liked = False
    else:
        db.add(SocialLike(
            build_id=build.id,
            author_user_id=user.id,
            author_display_name=user.display_name,
            server_name=cfg.server_name,
        ))
        liked = True
    await db.commit()
    await _push_event_safe(db, build, "like", {
        "liked": liked,
        "author_display_name": user.display_name,
        "server_name": cfg.server_name,
    })
    return {"liked": liked, "like_count": await _like_count(db, build.id)}


@router.get("/posts/{post_id}/likes")
async def list_likes(
    post_id: str,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_premium),
) -> dict:
    build = await _get_published(db, post_id)
    rows = await db.scalars(
        select(SocialLike).where(SocialLike.build_id == build.id).order_by(SocialLike.created_at.desc())
    )
    return {
        "items": [
            {
                "id": like.id,
                "author_display_name": like.author_display_name,
                "server_name": like.server_name,
                "created_at": like.created_at.isoformat(),
            }
            for like in rows
        ]
    }


async def _push_event_safe(db: AsyncSession, build: SocialBuild, kind: str, payload: dict) -> None:
    """Fan a comment/like out to the hub so remote copies stay in sync (FD-1).

    Events reference the build id on its origin server: the local id for local
    builds, the origin id for remote copies (so the origin can match them).
    """
    cfg = await get_server_config(db)
    origin_build_id = build.remote_build_id if build.origin == "remote" else build.id
    try:
        await federation.push_event(cfg, origin_build_id, kind, payload)
    except (FederationUnavailable, Exception) as exc:
        logger.warning("social_event_push_failed", kind=kind, build_id=build.id, error=str(exc))


@router.post("/posts/{post_id}/report", status_code=201)
async def report_post(
    post_id: str,
    payload: ReportIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_premium_write),
    _rl: None = Depends(social_rate_limit(10)),
) -> dict:
    """Report a build post for review (AUT-896).

    Keeps a local moderation row and pushes a `report` event to the hub so the
    operator can review it across servers. Hub failures never fail the report
    — the local record still stands. Ownership check matches delete (404 for
    non-existent posts, PW-8).
    """
    build = await _get_published(db, post_id)
    existing = await db.scalar(select(SocialBuildFlag).where(
        SocialBuildFlag.build_id == build.id,
        SocialBuildFlag.flagged_by_user_id == user.id,
    ))
    if existing:
        existing.reason = payload.reason
    else:
        db.add(SocialBuildFlag(
            build_id=build.id,
            flagged_by_user_id=user.id,
            reason=payload.reason,
        ))
    await db.commit()
    cfg = await get_server_config(db)
    if cfg.federation_enabled and cfg.hub_status == "registered":
        origin_build_id = build.remote_build_id if build.origin == "remote" else build.id
        try:
            await federation.push_report(
                cfg, origin_build_id, payload.reason, user.display_name, cfg.server_name
            )
        except (FederationUnavailable, Exception) as exc:
            logger.warning("social_report_push_failed", build_id=build.id, error=str(exc))
    return {"reported": True}


@router.post("/posts/{post_id}/share-link")
async def create_share_link(
    post_id: str,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_premium_write),
    _rl: None = Depends(social_rate_limit(10)),
) -> dict:
    build = await _get_published(db, post_id)
    if build.origin == "remote":
        raise HTTPException(
            status_code=400,
            detail="Share links for remote builds resolve on their origin server",
        )
    if not build.share_token:
        build.share_token = secrets.token_urlsafe(16)
        await db.commit()
    return {"token": build.share_token, "url": f"/social/share/{build.share_token}"}


@router.get("/share/{token}")
async def resolve_share_link(
    token: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_premium),
) -> dict:
    build = await db.scalar(select(SocialBuild).where(SocialBuild.share_token == token))
    if not build or build.status != "published":
        raise HTTPException(status_code=404, detail="Build not found")
    return await _serialize(db, build, user)

def _reject_oversized_content_length(request: Request) -> None:
    """Return 413 on a declared Content-Length past the cap before any body read.

    Must resolve before the UploadFile dependency so the multipart body is never
    parsed/buffered for oversized uploads. Missing or lying Content-Length is
    covered by the bounded read_upload() inside the handler.
    """
    declared = request.headers.get("content-length")
    if declared is not None and declared.isdigit() and int(declared) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File too large (max 15MB)")


@router.post("/uploads", status_code=201)
async def upload(
    _size_guard: None = Depends(_reject_oversized_content_length),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_premium_write),
    _rl: None = Depends(social_rate_limit(10)),
) -> dict:
    try:
        data = await read_upload(file)
        key, url, width, height = await upload_photo(user.id, data, file.content_type)
    except MediaError as exc:
        raise HTTPException(status_code=415, detail=str(exc))
    photo = SocialPhoto(uploader_user_id=user.id, file_key=key, width=width, height=height)
    db.add(photo)
    await db.commit()
    return {"id": photo.id, "url": url}


@router.delete("/posts/{post_id}", status_code=204)
async def delete_post(
    post_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_premium_write),
) -> None:
    """Unshare a build (takedown propagates via the hub).

    Authors may unshare their own builds; admins may remove any build on their
    server (local or federated copy) directly from the community pages
    (AUT-902). Non-owners get a 404, not a 403, so they cannot tell a post
    exists (PW-8).
    """
    build = await _get_published(db, post_id)
    is_author = build.author_user_id == user.id
    if not is_author and user.role != "admin":
        raise HTTPException(status_code=404, detail="Post not found")
    origin = build.origin
    await _tombstone_removed_build(db, build)
    # Bulk deletes/update run immediately, so every child row is gone before the
    # parent DELETE — an ORM db.delete loop does not order child deletes first
    # (no relationship/cascade) and 500s on the FK (AUT-703, AUT-762).
    await db.execute(
        update(SocialPhoto)
        .where(SocialPhoto.build_id == build.id)
        .values(build_id=None)
    )
    await db.execute(delete(SocialComment).where(SocialComment.build_id == build.id))
    await db.execute(delete(SocialLike).where(SocialLike.build_id == build.id))
    await db.execute(delete(SocialShareScope).where(SocialShareScope.build_id == build.id))
    await db.execute(delete(SocialBuildFlag).where(SocialBuildFlag.build_id == build.id))
    await db.delete(build)
    await db.commit()
    # Takedown fan-out for locally-hosted posts only; a federated copy's
    # origin is another server, so removing the local copy stays local.
    if origin == "local":
        cfg = await get_server_config(db)
        if cfg.federation_enabled and cfg.hub_status == "registered" and cfg.hub_server_id:
            try:
                await federation.push_removed(cfg, str(build.id), "build")
            except (FederationUnavailable, Exception) as exc:
                logger.warning("social_remove_push_failed", build_id=build.id, error=str(exc))


@router.post("/posts/{post_id}/flag", status_code=201)
async def flag_build(
    post_id: str,
    payload: FlagIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_premium_write),
    _rl: None = Depends(social_rate_limit(5)),
    _user_rl: None = Depends(social_user_rate_limit("builds-flag", 5)),
) -> dict:
    """Report a build post (AUT-883 moderation queue). Deduped per user."""
    build = await _get_published(db, post_id)
    reason = _plaintext(payload.reason).strip()
    if not reason:
        raise HTTPException(status_code=422, detail="Reason cannot be empty")
    existing = await db.scalar(
        select(SocialBuildFlag).where(
            SocialBuildFlag.build_id == build.id,
            SocialBuildFlag.flagged_by_user_id == user.id,
            SocialBuildFlag.comment_id.is_(None),
        )
    )
    if existing:
        raise HTTPException(status_code=409, detail="You already flagged this post")
    db.add(SocialBuildFlag(
        build_id=build.id,
        flagged_by_user_id=user.id,
        reason=reason,
    ))
    await db.commit()
    return {"message": "Flag submitted for review"}


@router.post("/posts/{post_id}/comments/{comment_id}/flag", status_code=201)
async def flag_build_comment(
    post_id: str,
    comment_id: str,
    payload: FlagIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_premium_write),
    _rl: None = Depends(social_rate_limit(5)),
    _user_rl: None = Depends(social_user_rate_limit("builds-flag-comment", 5)),
) -> dict:
    """Report a comment on a build (AUT-883 moderation queue)."""
    build = await _get_published(db, post_id)
    comment = await db.get(SocialComment, comment_id)
    if not comment or comment.build_id != build.id:
        raise HTTPException(status_code=404, detail="Comment not found")
    reason = _plaintext(payload.reason).strip()
    if not reason:
        raise HTTPException(status_code=422, detail="Reason cannot be empty")
    existing = await db.scalar(
        select(SocialBuildFlag).where(
            SocialBuildFlag.comment_id == comment.id,
            SocialBuildFlag.flagged_by_user_id == user.id,
        )
    )
    if existing:
        raise HTTPException(status_code=409, detail="You already flagged this comment")
    db.add(SocialBuildFlag(
        build_id=build.id,
        comment_id=comment.id,
        flagged_by_user_id=user.id,
        reason=reason,
    ))
    await db.commit()


# ---------------------------------------------------------------------------
# Public SEO / discovery surface (AUT-403-SEO).
#
# These routes require no auth: share links and public profiles are meant to
# be indexed and rendered with Open Graph / Twitter meta tags by crawlers and
# social scrapers. Only published, opted-in builds surface here (a build only
# receives a share token when its author creates a share link), so nothing
# private is exposed. When the social feature is disabled by the admin every
# route below 403s, matching the rest of the social API.
# ---------------------------------------------------------------------------

public_router = APIRouter(prefix="/social/public", tags=["social-public"])

_MAX_PAGE = 100


def _seo_title(title: str, fallback: str) -> str:
    return (title or "").strip() or fallback


async def _public_build_payload(db: AsyncSession, build: SocialBuild) -> dict:
    data = await _serialize(db, build, None)
    vehicle_id = build.vehicle_id
    data["vehicle_id"] = vehicle_id
    data["insight_url"] = f"/api/v1/mods/{vehicle_id}/impact" if vehicle_id else None
    data["share_page_url"] = f"/social/share/{build.share_token}" if build.share_token else None
    if build.author_user_id:
        data["profile_url"] = f"/u/{build.author_user_id}"
    return data


def _seo_html(
    title: str,
    description: str,
    image_url: str | None,
    canonical: str,
    body: str,
    extra_head: str = "",
) -> str:
    image_meta = (
        f'<meta property="og:image" content="{_html.escape(image_url, quote=True)}">'
        f'<meta name="twitter:image" content="{_html.escape(image_url, quote=True)}">'
        if image_url
        else ""
    )
    ld = {
        "@context": "https://schema.org",
        "@type": "WebPage",
        "@id": canonical,
        "name": title,
        "description": description,
        "url": canonical,
        "image": image_url,
        "publisher": {
            "@type": "Organization",
            "name": "AutoBrain",
            "url": "/",
        },
    }
    return (
        "<!DOCTYPE html>"
        "<html><head>"
        "<meta charset='utf-8'>"
        "<meta name='robots' content='index,follow'>"
        f"<meta name='description' content='{_html.escape(description, quote=True)}'>"
        f"<meta property='og:title' content='{_html.escape(title, quote=True)}'>"
        f"<meta property='og:description' content='{_html.escape(description, quote=True)}'>"
        f"<meta property='og:type' content='website'>"
        f"{image_meta}"
        f"<meta property='og:url' content='{_html.escape(canonical, quote=True)}'>"
        f"<link rel='canonical' href='{_html.escape(canonical, quote=True)}'>"
        f"<meta name='twitter:card' content='summary_large_image'>"
        f"<meta name='twitter:title' content='{_html.escape(title, quote=True)}'>"
        f"<meta name='twitter:description' content='{_html.escape(description, quote=True)}'>"
        f"{extra_head}"
        f"<script type='application/ld+json'>{json.dumps(ld, ensure_ascii=False).replace("</", "<\/")}</script>"
        f"<title>{_html.escape(title, quote=True)} — AutoBrain Community Garage</title>"
        "</head>"
        f"<body>{body}</body></html>"
    )


@public_router.get("/share/{token}", response_class=HTMLResponse)
async def public_share_page(
    token: str,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(require_social_feature),
) -> HTMLResponse:
    """Public share page with Open Graph meta tags (no auth)."""
    build = await db.scalar(
        select(SocialBuild).where(SocialBuild.share_token == token)
    )
    if not build or build.status != "published":
        raise HTTPException(status_code=404, detail="Build not found")
    payload = await _public_build_payload(db, build)
    title = _seo_title(
        build.title, f"Shared build by {payload['author_display_name']}"
    )
    description = build.caption or (
        f"A shared build by {payload['author_display_name']} "
        f"from {payload['server_name'] or 'AutoBrain'}"
    )
    image_url = payload.get("photos", [None])[0] if payload.get("photos") else None
    insight_link = (
        f'<p><a href="{payload["insight_url"]}">Mod-impact insights</a></p>'
        if payload.get("insight_url")
        else ""
    )
    byline = f"By {_html.escape(payload['author_display_name'], quote=True)}"
    if payload["server_name"]:
        byline += f" from {_html.escape(payload['server_name'], quote=True)}"
    body = (
        f"<h1>{_html.escape(title, quote=True)}</h1>"
        f"<p>{_html.escape(description, quote=True)}</p>"
        f"<p>{byline}</p>"
        f"<p><a href='{payload['share_page_url']}'>View shared build</a></p>"
        f"{insight_link}"
        f"<p>{payload['like_count']} likes · {payload['comment_count']} comments</p>"
    )
    return HTMLResponse(
        content=_seo_html(title, description, image_url, payload["share_page_url"], body),
        status_code=200,
    )


@public_router.get("/share/{token}/json")
async def public_share_json(
    token: str,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(require_social_feature),
) -> dict:
    """Public share payload for crawlers/scrapers (no auth)."""
    build = await db.scalar(
        select(SocialBuild).where(SocialBuild.share_token == token)
    )
    if not build or build.status != "published":
        raise HTTPException(status_code=404, detail="Build not found")
    return await _public_build_payload(db, build)


@public_router.get("/profile/{user_id}", response_class=HTMLResponse)
async def public_profile_page(
    user_id: str,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(require_social_feature),
) -> HTMLResponse:
    """Public profile page listing a user's published builds (no auth)."""
    rows = await db.scalars(
        select(SocialBuild)
        .where(
            SocialBuild.author_user_id == user_id,
            SocialBuild.status == "published",
        )
        .order_by(desc(SocialBuild.created_at))
        .limit(20)
    )
    builds = list(rows)
    if not builds:
        raise HTTPException(status_code=404, detail="Profile not found")
    user = await db.get(User, user_id)
    display_name = user.display_name if user else "Unknown"
    server_name = builds[0].server_name
    title = f"{display_name}'s Community Garage"
    description = f"Shared builds by {display_name}" + (
        f" from {server_name}" if server_name else ""
    )
    image_url = None
    first = await _public_build_payload(db, builds[0])
    if first.get("photos"):
        image_url = first["photos"][0]
    payloads = [await _public_build_payload(db, b) for b in builds]
    items = "".join(
        f"<li><a href='{p['share_page_url']}'>{_html.escape(p['title'] or 'Untitled build', quote=True)}</a></li>"
        for p in payloads
        if p.get("share_page_url")
    )
    body = (
        f"<h1>{_html.escape(title, quote=True)}</h1>"
        f"<p>{_html.escape(description, quote=True)}</p>"
        f"<ul>{items}</ul>"
    )
    return HTMLResponse(
        content=_seo_html(
            title, description, image_url, f"/u/{user_id}", body,
            extra_head=f"<meta property='og:site_name' content='AutoBrain Community Garage'>",
        ),
        status_code=200,
    )


@public_router.get("/profile/{user_id}/json")
async def public_profile_json(
    user_id: str,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(require_social_feature),
) -> dict:
    """Public profile payload for crawlers/scrapers (no auth)."""
    rows = await db.scalars(
        select(SocialBuild)
        .where(
            SocialBuild.author_user_id == user_id,
            SocialBuild.status == "published",
        )
        .order_by(desc(SocialBuild.created_at))
        .limit(20)
    )
    builds = list(rows)
    if not builds:
        raise HTTPException(status_code=404, detail="Profile not found")
    user = await db.get(User, user_id)
    return {
        "user_id": user_id,
        "display_name": user.display_name if user else "Unknown",
        "server_name": builds[0].server_name,
        "build_count": len(builds),
        "builds": [await _public_build_payload(db, b) for b in builds],
    }


@public_router.get("/discover")
async def discover(
    limit: int = Query(default=20, ge=1, le=_MAX_PAGE),
    cursor: str | None = Query(default=None, max_length=64),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(require_social_feature),
) -> dict:
    """Public discovery feed hook: recent published builds (no auth)."""
    stmt = (
        select(SocialBuild)
        .where(SocialBuild.status == "published")
        .order_by(desc(SocialBuild.created_at))
        .limit(limit)
    )
    if cursor:
        try:
            when = datetime.fromisoformat(cursor)
        except ValueError:
            when = None
        if when is not None:
            stmt = stmt.where(SocialBuild.created_at < when)
    rows = await db.scalars(stmt)
    items = [await _public_build_payload(db, b) for b in rows]
    next_cursor = items[-1]["created_at"] if len(items) == limit else None
    return {"items": items, "next_cursor": next_cursor}


@public_router.get("/sitemap.xml", response_class=Response)
async def sitemap(
    db: AsyncSession = Depends(get_db),
    _: None = Depends(require_social_feature),
) -> Response:
    """XML sitemap of discoverable share pages and public profiles."""
    tokens = await db.scalars(
        select(SocialBuild.share_token)
        .where(
            SocialBuild.status == "published",
            SocialBuild.share_token.is_not(None),
        )
        .limit(2000)
    )
    user_ids = await db.scalars(
        select(SocialBuild.author_user_id)
        .where(
            SocialBuild.status == "published",
            SocialBuild.author_user_id.is_not(None),
        )
        .distinct()
        .limit(500)
    )
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', "<urlset xmlns='http://www.sitemaps.org/schemas/sitemap/0.9'>"]
    for token in tokens:
        lines.append(
            f"  <url><loc>/social/share/{token}</loc><changefreq>monthly</changefreq></url>"
        )
    for user_id in user_ids:
        lines.append(
            f"  <url><loc>/u/{user_id}</loc><changefreq>monthly</changefreq></url>"
        )
    lines.append("</urlset>")
    return Response(content="\n".join(lines), media_type="application/xml", status_code=200)


@public_router.get("/robots.txt", response_class=PlainTextResponse)
async def robots_txt() -> PlainTextResponse:
    """Robots guidance pointing crawlers at the public sitemap."""
    return PlainTextResponse(
        content="User-agent: *\nAllow: /social/share/\nAllow: /u/\nSitemap: /sitemap.xml\n",
        status_code=200,
    )
    return {"message": "Flag submitted for review"}
