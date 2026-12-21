from fastapi import APIRouter, Query, Depends
from pydantic import BaseModel
from typing import List, Optional
import uuid, datetime

from app.api.deps import get_current_user
from app.models.user import User

router = APIRouter(prefix="/reminders", tags=["reminders"])
_STORE: List[dict] = []


class ReminderIn(BaseModel):
    vehicleId: str
    kind: str
    dueDate: str
    message: Optional[str] = None


class ReminderOut(ReminderIn):
    id: str
    createdAt: str
    userId: str


@router.post("", response_model=ReminderOut)
async def create_reminder(
    body: ReminderIn,
    user: User = Depends(get_current_user),
):
    rec = {
        "id": str(uuid.uuid4()),
        "createdAt": datetime.datetime.utcnow().isoformat(),
        "userId": user.id,
        **body.model_dump(),
    }
    _STORE.append(rec)
    return ReminderOut(**rec)


@router.get("", response_model=List[ReminderOut])
async def list_reminders(
    vehicleId: Optional[str] = Query(None),
    user: User = Depends(get_current_user),
):
    items = [r for r in _STORE if r["userId"] == user.id]
    if vehicleId is not None:
        items = [r for r in items if r["vehicleId"] == vehicleId]
    return [ReminderOut(**r) for r in items]
