"""Repair Intelligence Layer API (AUT-402 / §4.5)."""
import re, time
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.deps import get_current_user
from app.core.config import settings
from app.core.logging import get_logger
from app.db.session import get_db
from app.models.diagnostic import Diagnostic
from app.models.repair_hint import RepairHint, RepairHintFeedback
from app.models.user import User
from app.services.ownership import get_accessible_vehicle
from app.services.rate_limit import _bump
from app.schemas.repair_hint import (RepairHintFeedbackRequest, RepairHintFeedbackOut, RepairHintOut, compute_adjusted_confidence, flag_rate, should_auto_retire)
logger = get_logger(__name__)
router = APIRouter(prefix="/repair-hints", tags=["repair_hints"])
_WORD_RE = re.compile(r"[a-z0-9]+")
_DTC_RE = re.compile(r"^[PCBU][0-9A-F]{4}$")
FEEDBACK_LIMIT = 30
FEEDBACK_KEY_TTL = 7200
def _normalize_codes(codes):
    seen, out = set(), []
    for raw in codes:
        code = (raw or "").strip().upper()
        if not code or code in seen or not _DTC_RE.match(code): continue
        seen.add(code); out.append(code)
    return out
def _tokens(text):
    return _WORD_RE.findall(text.lower()) if text else []
def _hint_tokens(hint):
    return set(_tokens(" ".join([hint.title or "", hint.description or "", *(hint.recommended_actions or [])])))
def _matches_symptom(hint, tokens):
    return bool(set(tokens) & _hint_tokens(hint))
async def require_repair_feedback_rate_limit(user: User = Depends(get_current_user)):
    now = int(time.time())
    key = f"repair_feedback:hour:{user.id}:{now // 3600}"
    try:
        count = await _bump(key, FEEDBACK_KEY_TTL)
    except Exception as exc:
        logger.warning("repair_feedback_rate_limit_unavailable", user_id=str(user.id), error=str(exc))
        return user
    if count > FEEDBACK_LIMIT:
        raise HTTPException(status_code=429, detail=f"Repair feedback limit reached ({FEEDBACK_LIMIT}/hour). Try again later.", headers={"Retry-After": "3600"})
    return user
def _feedback_counts(row):
    return (row.helpful if row and row.helpful is not None else 0, row.not_helpful if row and row.not_helpful is not None else 0, row.flagged if row and row.flagged is not None else 0)
@router.get("", response_model=list[RepairHintOut])
async def list_repair_hints(codes: list[str] = Query(default=[]), symptom: str | None = Query(default=None, max_length=200), db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    if not settings.REPAIR_HINTS_ENABLED:
        raise HTTPException(status_code=404, detail="Repair hints are not enabled")
    norm_codes = _normalize_codes(codes)
    if not norm_codes: raise HTTPException(status_code=422, detail="At least one valid OBD code is required")
    if len(norm_codes) > 20: raise HTTPException(status_code=422, detail="Maximum 20 OBD codes")
    rows = (await db.execute(select(RepairHint).where(RepairHint.code.in_(norm_codes), RepairHint.status == "published"))).scalars().all()
    count_rows = (await db.execute(select(RepairHintFeedback.hint_id, func.count().filter(RepairHintFeedback.verdict == "helpful").label("helpful"), func.count().filter(RepairHintFeedback.verdict == "not_helpful").label("not_helpful"), func.count().filter(RepairHintFeedback.verdict == "flagged").label("flagged")).group_by(RepairHintFeedback.hint_id))).all()
    counts = {row.hint_id: row for row in count_rows}
    symptom_tokens = _tokens(symptom) if symptom else []
    def adjusted(hint):
        h, n, f = _feedback_counts(counts.get(hint.id))
        return compute_adjusted_confidence(hint.base_confidence, hint.provenance_type, h, n, f)
    def build_out(hint, confidence, counts_row):
        h, n, f = _feedback_counts(counts_row)
        return RepairHintOut(id=hint.id, code=hint.code, title=hint.title, description=hint.description, base_confidence=hint.base_confidence, driveability=hint.driveability, provenance_type=hint.provenance_type, status=hint.status, version=hint.version, authored_by=hint.authored_by, reviewed_by=hint.reviewed_by, reviewed_at=hint.reviewed_at, review_notes=hint.review_notes, recommended_actions=hint.recommended_actions or [], source_ref=hint.source_ref, confidence_rationale=hint.confidence_rationale, disclaimer=hint.disclaimer, confidence=float(confidence), helpful_count=h, not_helpful_count=n, flag_count=f)
    by_code = {c: [] for c in norm_codes}
    for h in rows: by_code.setdefault(h.code, []).append(h)
    out = []
    for code in norm_codes:
        hints = list(by_code.get(code, []))
        if symptom_tokens:
            matched = [h for h in hints if _matches_symptom(h, symptom_tokens)]
            unmatched = [h for h in hints if h not in matched]
            hints = matched + unmatched
        hints.sort(key=lambda h: adjusted(h))
        for h in hints:
            out.append(build_out(h, adjusted(h), counts.get(h.id)))
    return out
@router.post("/{hint_id}/feedback", response_model=RepairHintFeedbackOut)
async def submit_feedback(hint_id: str, payload: RepairHintFeedbackRequest, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user), _: User = Depends(require_repair_feedback_rate_limit)):
    if not settings.REPAIR_HINTS_ENABLED:
        raise HTTPException(status_code=404, detail="Repair hints are not enabled")
    hint = await db.get(RepairHint, hint_id)
    if not hint: raise HTTPException(status_code=404, detail="Repair hint not found")
    if hint.status == "retired": raise HTTPException(status_code=409, detail="Repair hint is retired")
    if hint.status != "published": raise HTTPException(status_code=404, detail="Repair hint not found")
    if payload.diagnostic_id:
        diag = await db.get(Diagnostic, payload.diagnostic_id)
        if not diag: raise HTTPException(status_code=404, detail="Diagnostic not found")
        await get_accessible_vehicle(db, diag.vehicle_id, user)
        if hint.code not in (diag.obd_codes or []):
            raise HTTPException(status_code=422, detail="Hint code is not among the diagnostic\'s persisted obd_codes")
    now = datetime.now(timezone.utc)
    existing = (await db.execute(select(RepairHintFeedback).where(RepairHintFeedback.hint_id == hint_id, RepairHintFeedback.user_id == user.id, RepairHintFeedback.diagnostic_id == payload.diagnostic_id))).scalars().first()
    if existing:
        existing.verdict = payload.verdict; existing.flag_reason = payload.flag_reason; existing.note = payload.note; existing.updated_at = now
    else:
        new_fb = RepairHintFeedback(hint_id=hint_id, user_id=user.id, diagnostic_id=payload.diagnostic_id, verdict=payload.verdict, flag_reason=payload.flag_reason, note=payload.note, created_at=now, updated_at=now)
        db.add(new_fb)
        try:
            await db.flush()
        except IntegrityError:
            await db.rollback()
            existing = (await db.execute(select(RepairHintFeedback).where(RepairHintFeedback.hint_id == hint_id, RepairHintFeedback.user_id == user.id, RepairHintFeedback.diagnostic_id == payload.diagnostic_id))).scalars().first()
            if existing:
                existing.verdict = payload.verdict; existing.flag_reason = payload.flag_reason; existing.note = payload.note; existing.updated_at = now
            else: raise
    await db.commit()
    agg = (await db.execute(select(func.count().filter(RepairHintFeedback.verdict == "helpful").label("helpful"), func.count().filter(RepairHintFeedback.verdict == "not_helpful").label("not_helpful"), func.count().filter(RepairHintFeedback.verdict == "flagged").label("flagged")).where(RepairHintFeedback.hint_id == hint_id))).mappings().first()
    helpful, not_helpful, flags = _feedback_counts(agg)
    rate = flag_rate(helpful, not_helpful, flags)
    if should_auto_retire(flags, rate):
        hint.status = "retired"; await db.commit()
    return RepairHintFeedbackOut(hint_id=hint_id, verdict=payload.verdict, helpful_count=helpful, not_helpful_count=not_helpful, flag_count=flags)
