"""Admin content management: edit lessons/questions/objectives, coverage report, reseed."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import require_admin
from ..content_loader import REQUIRED_SECTIONS, ContentError, _validate_question, split_sections
from ..db import get_db
from ..models import Attempt, Day, Domain, ExamAttempt, Lesson, Objective, Question, User
from ..seed import seed

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])
MIN_QUESTIONS_PER_OBJECTIVE = 10


class LessonIn(BaseModel):
    title: str
    body_md: str
    objectives: list[str]
    last_reviewed: str | None = None


class QuestionIn(BaseModel):
    objective_id: str
    difficulty: str
    qtype: str = "single"
    scenario: str = ""
    stem: str
    options: list[dict]
    correct: list[str]
    explanation: str
    trap: str
    active: bool = True


class ObjectiveIn(BaseModel):
    title: str
    knowledge: list[str] = []
    skills: list[str] = []
    last_reviewed: str | None = None


class DomainIn(BaseModel):
    name: str
    weight: float
    summary: str = ""


@router.get("/coverage")
def coverage(db: Session = Depends(get_db)):
    """Acceptance check: every objective needs a lesson and enough questions; every day needs content."""
    lessons = db.scalars(select(Lesson)).all()
    counts = dict(db.execute(select(Question.objective_id, func.count()).where(Question.active)
                             .group_by(Question.objective_id)).all())
    rows, problems = [], []
    for o in db.scalars(select(Objective).order_by(Objective.id)):
        ls = [l.slug for l in lessons if o.id in l.objectives]
        n = counts.get(o.id, 0)
        rows.append({"id": o.id, "title": o.title, "lessons": ls, "questions": n, "last_reviewed": o.last_reviewed})
        if not ls:
            problems.append(f"Objective {o.id} has no lesson")
        if n < MIN_QUESTIONS_PER_OBJECTIVE:
            problems.append(f"Objective {o.id} has only {n} questions (min {MIN_QUESTIONS_PER_OBJECTIVE})")
    for d in db.scalars(select(Day)):
        if not d.lesson_slugs and d.id != 14:
            problems.append(f"Day {d.id} has no lessons")
        if not d.lab:
            problems.append(f"Day {d.id} has no lab")
    total_q = sum(counts.values())
    if total_q < 500:
        problems.append(f"Question bank has {total_q} active questions (target 500)")
    return {"objectives": rows, "total_questions": total_q, "total_lessons": len(lessons), "problems": problems}


@router.get("/stats")
def stats(db: Session = Depends(get_db)):
    return {"users": db.query(User).count(), "attempts": db.query(Attempt).count(),
            "mock_attempts": db.query(ExamAttempt).count(),
            "questions": db.query(Question).filter(Question.active).count(), "lessons": db.query(Lesson).count()}


@router.get("/lessons/{slug}")
def get_lesson(slug: str, db: Session = Depends(get_db)):
    l = db.get(Lesson, slug)
    if not l:
        raise HTTPException(404)
    return {"slug": l.slug, "title": l.title, "body_md": l.body_md, "objectives": l.objectives,
            "last_reviewed": l.last_reviewed, "admin_edited": l.admin_edited}


@router.put("/lessons/{slug}")
def put_lesson(slug: str, body: LessonIn, db: Session = Depends(get_db)):
    l = db.get(Lesson, slug)
    if not l:
        raise HTTPException(404)
    missing = [s for s in REQUIRED_SECTIONS if s not in split_sections(body.body_md)]
    if missing:
        raise HTTPException(400, f"Lesson must keep all required sections. Missing: {missing}")
    if bad := [o for o in body.objectives if not db.get(Objective, o)]:
        raise HTTPException(400, f"Unknown objectives {bad}")
    l.title, l.body_md, l.objectives = body.title, body.body_md, body.objectives
    l.last_reviewed = body.last_reviewed or date.today().isoformat()
    l.admin_edited = True
    db.commit()
    return {"ok": True}


def _question_dict(q: Question) -> dict:
    return {"id": q.id, "objective_id": q.objective_id, "difficulty": q.difficulty, "qtype": q.qtype,
            "scenario": q.scenario, "stem": q.stem, "options": q.options, "correct": q.correct,
            "explanation": q.explanation, "trap": q.trap, "active": q.active, "last_reviewed": q.last_reviewed}


@router.get("/questions/{qid}")
def get_question(qid: str, db: Session = Depends(get_db)):
    q = db.get(Question, qid)
    if not q:
        raise HTTPException(404)
    return _question_dict(q)


def _check(body: QuestionIn, db: Session):
    if not db.get(Objective, body.objective_id):
        raise HTTPException(400, "Unknown objective")
    try:
        _validate_question("admin", {"id": "new", "objective": body.objective_id, "difficulty": body.difficulty,
                                     "stem": body.stem, "explanation": body.explanation, "trap": body.trap,
                                     "options": body.options, "correct": body.correct, "type": body.qtype})
    except ContentError as e:
        raise HTTPException(400, str(e))
    for o in body.options:
        if not all(o.get(k) for k in ("key", "text", "why")):
            raise HTTPException(400, "Each option needs key, text and why")


@router.put("/questions/{qid}")
def put_question(qid: str, body: QuestionIn, db: Session = Depends(get_db)):
    _check(body, db)
    q = db.get(Question, qid)
    if not q:
        raise HTTPException(404)
    for k, v in body.model_dump().items():
        setattr(q, k, v)
    q.domain_id = int(body.objective_id.split(".")[0])
    q.last_reviewed, q.admin_edited = date.today().isoformat(), True
    db.commit()
    return _question_dict(q)


@router.post("/questions")
def new_question(body: QuestionIn, db: Session = Depends(get_db)):
    _check(body, db)
    dom = int(body.objective_id.split(".")[0])
    n = db.query(Question).filter(Question.id.like(f"A{dom}-%")).count() + 1
    q = Question(id=f"A{dom}-{n:03d}", domain_id=dom, last_reviewed=date.today().isoformat(),
                 admin_edited=True, **body.model_dump())
    db.add(q)
    db.commit()
    return _question_dict(q)


@router.put("/objectives/{oid}")
def put_objective(oid: str, body: ObjectiveIn, db: Session = Depends(get_db)):
    o = db.get(Objective, oid)
    if not o:
        raise HTTPException(404)
    o.title, o.knowledge, o.skills = body.title, body.knowledge, body.skills
    o.last_reviewed = body.last_reviewed or date.today().isoformat()
    db.commit()
    return {"ok": True}


@router.put("/domains/{did}")
def put_domain(did: int, body: DomainIn, db: Session = Depends(get_db)):
    d = db.get(Domain, did)
    if not d:
        raise HTTPException(404)
    if not 0 < body.weight <= 1:
        raise HTTPException(400, "weight must be a fraction between 0 and 1 (e.g. 0.27)")
    d.name, d.weight, d.summary = body.name, body.weight, body.summary
    db.commit()
    return {"ok": True}


@router.post("/reseed")
def reseed(force: bool = False, db: Session = Depends(get_db)):
    try:
        return {"loaded": seed(db, force=force)}
    except ContentError as e:
        raise HTTPException(400, f"Content validation failed: {e}")
