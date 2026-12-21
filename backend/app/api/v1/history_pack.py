"""Shareable history pack endpoints (AUT-1666).

All routes return 404 when HISTORY_PACK_ENABLED is false.
"""

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_write
from app.core.config import settings
from app.core.logging import get_logger
from app.core.storage import get_object
from app.db.session import get_db
from app.models.user import User
from app.schemas.history_pack import HistoryPackCreate, HistoryPackOut
from app.services.auth import client_ip
from app.services.history_pack import (
    _as_utc,
    create_history_pack,
    enforce_public_rate_limit,
    get_live_pack_by_token,
    hash_token,
    record_access_event,
    revoke_history_pack,
)
from app.services.ownership import get_owned_vehicle

logger = get_logger(__name__)
router = APIRouter(tags=["history-packs"])

_SECURITY_HEADERS = {
    "Cache-Control": "no-store",
    "Pragma": "no-cache",
    "Referrer-Policy": "no-referrer",
    "X-Robots-Tag": "noindex, nofollow",
    "X-Content-Type-Options": "nosniff",
}

def _require_enabled() -> None:
    if not settings.HISTORY_PACK_ENABLED:
        raise HTTPException(status_code=404, detail="Not found")

@router.post("/vehicles/{vehicle_id}/history-pack", response_model=HistoryPackOut, status_code=201)
async def create_vehicle_history_pack(
    vehicle_id: str,
    payload: HistoryPackCreate,
    response: Response,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> dict:
    _require_enabled()
    vehicle = await get_owned_vehicle(db, vehicle_id, user)
    pack, raw_token = await create_history_pack(
        db,
        vehicle,
        user,
        expires_in_hours=payload.expires_in_hours,
        fmt=payload.format,
        include_fields=payload.include_fields,
        confirmed=payload.confirm_include_fields,
    )
    for k, v in _SECURITY_HEADERS.items():
        response.headers[k] = v
    base = settings.APP_BASE_URL.rstrip("/")
    url = f"{base}{settings.API_V1_PREFIX}/history-packs/{raw_token}"
    return {"id": pack.id, "url": url, "expires_at": _as_utc(pack.expires_at)}

@router.delete("/vehicles/{vehicle_id}/history-pack/{pack_id}", status_code=204)
async def revoke_vehicle_history_pack(
    vehicle_id: str,
    pack_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_write),
) -> Response:
    _require_enabled()
    await get_owned_vehicle(db, vehicle_id, user)
    await revoke_history_pack(db, vehicle_id, pack_id)
    return Response(status_code=204, headers=_SECURITY_HEADERS)

@router.get("/history-packs/{token}")
async def fetch_public_history_pack(
    token: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> Response:
    _require_enabled()
    if len(token) > 256:
        raise HTTPException(status_code=404, detail="Not found")
    token_hash = hash_token(token)
    await enforce_public_rate_limit(client_ip(request), token_hash)
    pack = await get_live_pack_by_token(db, token)
    if pack is None:
        await record_access_event("unknown", "fetched", "not_found")
        raise HTTPException(status_code=404, detail="Not found", headers=_SECURITY_HEADERS)
    try:
        content = await get_object(pack.object_key)
    except Exception:
        await record_access_event(pack.id, "fetched", "missing_object")
        raise HTTPException(status_code=404, detail="Not found", headers=_SECURITY_HEADERS)
    await record_access_event(pack.id, "fetched", "ok")
    ext = "pdf" if pack.format == "pdf" else "zip"
    headers = dict(_SECURITY_HEADERS)
    headers["Content-Disposition"] = f'attachment; filename="autobrain-history.{ext}"'
    return Response(content=content, media_type=pack.content_type, headers=headers)
