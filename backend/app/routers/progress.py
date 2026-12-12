"""Completion tracking, study-time heartbeat and the 'resume where I stopped' pointer."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..db import get_db
from ..models import Completion, StudyDay, User

router = APIRouter(prefix="/api/progress", tags=["progress"])
KINDS = {"lesson", "lab", "project"}


class CompleteIn(BaseModel):
    kind: str
    ref: str
    data: dict = {}


class HeartbeatIn(BaseModel):
    seconds: int = Field(ge=0, le=300)        # client sends at most 5 minutes per beat
    path: str = ""


@router.post("/complete")
def complete(body: CompleteIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.kind not in KINDS:
        raise HTTPException(400, f"kind must be one of {sorted(KINDS)}")
    exists = db.scalar(select(Completion).where(Completion.user_id == user.id, Completion.kind == body.kind,
                                                Completion.ref == body.ref))
    if not exists:
        db.add(Completion(user_id=user.id, kind=body.kind, ref=body.ref, data=body.data))
        db.commit()
    return {"ok": True}


@router.delete("/complete/{kind}/{ref}")
def uncomplete(kind: str, ref: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = db.scalar(select(Completion).where(Completion.user_id == user.id, Completion.kind == kind,
                                           Completion.ref == ref))
    if c:
        db.delete(c)
        db.commit()
    return {"ok": True}


@router.post("/heartbeat")
def heartbeat(body: HeartbeatIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    today = date.today()
    row = db.get(StudyDay, (user.id, today))
    if row is None:
        row = StudyDay(user_id=user.id, day=today, seconds=0)
        db.add(row)
    row.seconds += body.seconds
    if body.path.startswith("#/") and not body.path.startswith(("#/exam/", "#/login", "#/register")):
        user.resume_path = body.path[:255]
        db.add(user)
    db.commit()
    return {"today_seconds": row.seconds}
