"""Question bank practice, lesson knowledge checks, daily assessments, bookmarks."""
import random

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..db import get_db
from ..models import Attempt, Bookmark, Completion, Day, Lesson, Question, User
from ..services import answered_map, full_question, is_correct, pick_balanced, public_question

router = APIRouter(prefix="/api", tags=["practice"])
PASS_MARK = 0.7


class AnswerIn(BaseModel):
    selected: list[str]
    context: str = "practice"


class BatchAnswersIn(BaseModel):
    answers: dict[str, list[str]]


class BookmarkIn(BaseModel):
    kind: str
    ref: str
    note: str = ""


@router.get("/questions")
def list_questions(domain: int | None = None, objective: str | None = None, difficulty: str | None = None,
                   qtype: str | None = None, status: str = "all", shuffle: bool = False,
                   limit: int = 20, offset: int = 0,
                   user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    stmt = select(Question).where(Question.active)
    if domain:
        stmt = stmt.where(Question.domain_id == domain)
    if objective:
        stmt = stmt.where(Question.objective_id == objective)
    if difficulty:
        stmt = stmt.where(Question.difficulty == difficulty)
    if qtype:
        stmt = stmt.where(Question.qtype == qtype)
    qs = db.scalars(stmt.order_by(Question.id)).all()
    answered = answered_map(db, user.id)
    if status == "unanswered":
        qs = [q for q in qs if q.id not in answered]
    elif status == "wrong":
        qs = [q for q in qs if answered.get(q.id) is False]
    elif status == "bookmarked":
        marks = {b.ref for b in db.scalars(select(Bookmark).where(Bookmark.user_id == user.id,
                                                                  Bookmark.kind == "question"))}
        qs = [q for q in qs if q.id in marks]
    if shuffle:
        random.shuffle(qs)
    limit = max(1, min(limit, 100))
    page = qs[offset: offset + limit]
    return {"total": len(qs), "items": [{**public_question(q), "status": (
        "unanswered" if q.id not in answered else ("correct" if answered[q.id] else "wrong"))} for q in page]}


@router.get("/questions/{qid}")
def get_question(qid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.get(Question, qid)
    if not q:
        raise HTTPException(404, "No such question")
    last = db.scalar(select(Attempt).where(Attempt.user_id == user.id, Attempt.question_id == qid,
                                           ~Attempt.context.startswith("mock")).order_by(Attempt.id.desc()))
    data = full_question(q) if last else public_question(q)
    data["last_attempt"] = {"selected": last.selected, "is_correct": last.is_correct} if last else None
    return data


@router.post("/questions/{qid}/answer")
def answer(qid: str, body: AnswerIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.get(Question, qid)
    if not q or not q.active:
        raise HTTPException(404, "No such question")
    if body.context.startswith("mock"):
        raise HTTPException(400, "Use the exam endpoints for mock exams")
    ok = is_correct(q, body.selected)
    db.add(Attempt(user_id=user.id, question_id=qid, selected=body.selected, is_correct=ok,
                   context=body.context[:60]))
    db.commit()
    return {"is_correct": ok, "selected": body.selected, "question": full_question(q)}


@router.get("/lessons/{slug}/quiz")
def lesson_quiz(slug: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    l = db.get(Lesson, slug)
    if not l:
        raise HTTPException(404, "No such lesson")
    qs = db.scalars(select(Question).where(Question.active, Question.objective_id.in_(l.objectives))).all()
    answered = answered_map(db, user.id)
    unseen = {q.id for q in qs if q.id not in answered}
    picked = pick_balanced(qs, 5, seed=f"lesson-{slug}-{user.id}-{len(answered)}", prefer_unseen=unseen)
    return [public_question(q) for q in picked]


def _assessment_questions(db: Session, day: Day) -> list[Question]:
    if day.id == 14 or not day.objectives:
        qs = db.scalars(select(Question).where(Question.active)).all()
        return pick_balanced(qs, 20, seed=f"day-{day.id}", key=lambda q: str(q.domain_id))
    qs = db.scalars(select(Question).where(Question.active, Question.objective_id.in_(day.objectives))).all()
    n = 20 if day.id in (7, 13) else 18
    return pick_balanced(qs, min(n, len(qs)), seed=f"day-{day.id}")


@router.get("/days/{day_id}/assessment")
def day_assessment(day_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    day = db.get(Day, day_id)
    if not day:
        raise HTTPException(404, "No such day")
    return {"day": day_id, "pass_mark": PASS_MARK,
            "questions": [public_question(q) for q in _assessment_questions(db, day)]}


@router.post("/days/{day_id}/assessment")
def submit_assessment(day_id: int, body: BatchAnswersIn, user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)):
    day = db.get(Day, day_id)
    if not day:
        raise HTTPException(404, "No such day")
    qs = _assessment_questions(db, day)
    review, correct = [], 0
    for q in qs:
        sel = body.answers.get(q.id, [])
        ok = is_correct(q, sel)
        correct += ok
        db.add(Attempt(user_id=user.id, question_id=q.id, selected=sel, is_correct=ok, context=f"day:{day_id}"))
        review.append({"selected": sel, "is_correct": ok, "question": full_question(q)})
    score = correct / len(qs) if qs else 0
    result = {"score": round(score, 3), "correct": correct, "total": len(qs), "passed": score >= PASS_MARK}
    prev = db.scalar(select(Completion).where(Completion.user_id == user.id, Completion.kind == "day_assessment",
                                              Completion.ref == str(day_id)))
    if prev:
        best = max(prev.data.get("best", 0), score)
        prev.data = {**result, "best": round(best, 3), "passed": best >= PASS_MARK,
                     "attempts": prev.data.get("attempts", 1) + 1}
    else:
        db.add(Completion(user_id=user.id, kind="day_assessment", ref=str(day_id),
                          data={**result, "best": round(score, 3), "attempts": 1}))
    db.commit()
    return {**result, "review": review}


@router.get("/bookmarks")
def bookmarks(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Bookmark).where(Bookmark.user_id == user.id).order_by(Bookmark.id.desc())).all()
    return [{"kind": b.kind, "ref": b.ref, "note": b.note} for b in rows]


@router.post("/bookmarks")
def add_bookmark(body: BookmarkIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.kind not in ("lesson", "question"):
        raise HTTPException(400, "kind must be lesson or question")
    exists = db.scalar(select(Bookmark).where(Bookmark.user_id == user.id, Bookmark.kind == body.kind,
                                              Bookmark.ref == body.ref))
    if not exists:
        db.add(Bookmark(user_id=user.id, kind=body.kind, ref=body.ref, note=body.note[:500]))
        db.commit()
    return {"ok": True}


@router.delete("/bookmarks/{kind}/{ref}")
def remove_bookmark(kind: str, ref: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    b = db.scalar(select(Bookmark).where(Bookmark.user_id == user.id, Bookmark.kind == kind, Bookmark.ref == ref))
    if b:
        db.delete(b)
        db.commit()
    return {"ok": True}
