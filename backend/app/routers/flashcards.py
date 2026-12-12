"""Flashcards with SM-2 spaced repetition (the algorithm used by Anki/SuperMemo)."""
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..db import get_db
from ..models import CardState, Flashcard, User, utcnow
from ..render import md

router = APIRouter(prefix="/api/flashcards", tags=["flashcards"])


class ReviewIn(BaseModel):
    grade: int = Field(ge=0, le=5)   # 0 = blackout … 5 = perfect recall


def sm2(state: CardState, grade: int) -> CardState:
    if grade < 3:
        state.reps, state.interval_days = 0, 0          # relearn: show again in this session/day
    else:
        state.reps += 1
        state.interval_days = 1 if state.reps == 1 else 6 if state.reps == 2 else round(state.interval_days * state.ease)
    state.ease = max(1.3, state.ease + (0.1 - (5 - grade) * (0.08 + (5 - grade) * 0.02)))
    state.due_at = utcnow() + (timedelta(minutes=10) if grade < 3 else timedelta(days=state.interval_days))
    return state


@router.get("/decks")
def decks(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    totals = dict(db.execute(select(Flashcard.deck, func.count()).group_by(Flashcard.deck)).all())
    states = {s.card_id: s for s in db.scalars(select(CardState).where(CardState.user_id == user.id))}
    now = utcnow()
    out = []
    for deck, n in sorted(totals.items()):
        ids = [c for (c,) in db.execute(select(Flashcard.id).where(Flashcard.deck == deck))]
        due = sum(1 for i in ids if i not in states or states[i].due_at <= now)
        learned = sum(1 for i in ids if i in states and states[i].reps >= 2)
        out.append({"deck": deck, "total": n, "due": due, "learned": learned})
    return out


@router.get("/due")
def due(deck: str | None = None, limit: int = 20, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    stmt = select(Flashcard)
    if deck:
        stmt = stmt.where(Flashcard.deck == deck)
    cards = db.scalars(stmt.order_by(Flashcard.id)).all()
    states = {s.card_id: s for s in db.scalars(select(CardState).where(CardState.user_id == user.id))}
    now = utcnow()
    due_cards = [c for c in cards if c.id not in states or states[c.id].due_at <= now]
    due_cards.sort(key=lambda c: (c.id in states, states[c.id].due_at if c.id in states else now))
    return [{"id": c.id, "deck": c.deck, "front_html": md(c.front), "back_html": md(c.back),
             "new": c.id not in states} for c in due_cards[:max(1, min(limit, 100))]]


@router.post("/{card_id}/review")
def review(card_id: str, body: ReviewIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not db.get(Flashcard, card_id):
        raise HTTPException(404, "No such card")
    state = db.get(CardState, (user.id, card_id)) or CardState(user_id=user.id, card_id=card_id, ease=2.5,
                                                                 interval_days=0, reps=0, due_at=utcnow())
    db.add(sm2(state, body.grade))
    db.commit()
    return {"interval_days": state.interval_days, "due_at": state.due_at.isoformat() + "Z", "ease": round(state.ease, 2)}
