"""Mock examination engine: 60 questions, 120 minutes, server-enforced deadline."""
import random
from collections import defaultdict
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..config import EXAM_MINUTES, EXAM_QUESTIONS, SCALED_PASS_REFERENCE
from ..db import get_db
from ..models import Attempt, Domain, ExamAttempt, Lesson, Objective, Question, User, utcnow
from ..readiness import domain_quotas
from ..services import answered_map, full_question, is_correct, public_question

router = APIRouter(prefix="/api/exams", tags=["exams"])
FIXED_MOCKS = 4
GRACE = timedelta(seconds=30)
DISCLAIMER = (f"The official exam reports a scaled score (pass reference {SCALED_PASS_REFERENCE}/1000). "
              "This mock shows raw percentages only; they cannot be converted to the official scale.")


class SaveIn(BaseModel):
    question_id: str
    selected: list[str] = []
    flagged: bool | None = None


def _quotas(db: Session) -> dict[int, int]:
    return domain_quotas({d.id: d.weight for d in db.scalars(select(Domain))}, EXAM_QUESTIONS)


def _order(qs: list[Question], seed) -> list[str]:
    """Group by scenario (as in the real exam), shuffled deterministically."""
    rng = random.Random(seed)
    by_scn = defaultdict(list)
    for q in qs:
        by_scn[q.scenario or "General"].append(q)
    names = sorted(by_scn)
    rng.shuffle(names)
    ids = []
    for n in names:
        rng.shuffle(by_scn[n])
        ids += [q.id for q in by_scn[n]]
    return ids


def fixed_mock_ids(db: Session, number: int) -> list[str]:
    """Mocks 1..4 use disjoint question sets so no question repeats across fixed mocks."""
    pool = defaultdict(list)
    for q in db.scalars(select(Question).where(Question.active).order_by(Question.id)):
        pool[q.domain_id].append(q)
    rng = random.Random(20261212)
    for d in pool:
        rng.shuffle(pool[d])
    quotas = _quotas(db)
    chosen = []
    for d, n in quotas.items():
        start = (number - 1) * n
        chunk = pool[d][start: start + n]
        if len(chunk) < n:
            raise HTTPException(500, f"Not enough domain {d} questions for mock {number}")
        chosen += chunk
    return _order(chosen, seed=number)


def random_mock_ids(db: Session, user_id: int) -> list[str]:
    seen = answered_map(db, user_id)
    rng = random.Random()
    chosen = []
    for d, n in _quotas(db).items():
        qs = db.scalars(select(Question).where(Question.active, Question.domain_id == d)).all()
        rng.shuffle(qs)
        qs.sort(key=lambda q: q.id in seen)       # unseen first
        chosen += qs[:n]
    return _order(chosen, seed=rng.random())


def _list_meta():
    items = [{"key": f"mock-{i}", "title": f"Full mock exam {i}",
              "description": "60 fixed questions, disjoint from the other fixed mocks."} for i in range(1, FIXED_MOCKS + 1)]
    items.append({"key": "random", "title": "Randomised mock",
                  "description": "60 questions drawn by domain weight, preferring questions you have not seen."})
    return items


@router.get("")
def list_exams(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    attempts = db.scalars(select(ExamAttempt).where(ExamAttempt.user_id == user.id)
                          .order_by(ExamAttempt.id.desc())).all()
    for a in attempts:
        _finalize_if_expired(db, a)
    return {"exams": _list_meta(), "format": {"questions": EXAM_QUESTIONS, "minutes": EXAM_MINUTES,
                                               "quotas": _quotas(db), "disclaimer": DISCLAIMER},
            "attempts": [{"id": a.id, "exam_key": a.exam_key, "status": a.status,
                          "started_at": a.started_at.isoformat() + "Z",
                          "percent": a.result.get("percent") if a.result else None} for a in attempts]}


@router.post("/{exam_key}/start")
def start(exam_key: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    active = db.scalar(select(ExamAttempt).where(ExamAttempt.user_id == user.id,
                                                 ExamAttempt.status == "in_progress"))
    if active and not _finalize_if_expired(db, active):
        return {"attempt_id": active.id, "resumed": True}
    if exam_key == "random":
        ids = random_mock_ids(db, user.id)
    elif exam_key.startswith("mock-") and exam_key[5:].isdigit() and 1 <= int(exam_key[5:]) <= FIXED_MOCKS:
        ids = fixed_mock_ids(db, int(exam_key[5:]))
    else:
        raise HTTPException(404, "Unknown exam")
    now = utcnow()
    att = ExamAttempt(user_id=user.id, exam_key=exam_key, question_ids=ids, answers={}, flagged=[],
                      started_at=now, deadline_at=now + timedelta(minutes=EXAM_MINUTES))
    db.add(att)
    db.commit()
    return {"attempt_id": att.id, "resumed": False}


def _get(db: Session, user: User, attempt_id: int) -> ExamAttempt:
    att = db.get(ExamAttempt, attempt_id)
    if not att or att.user_id != user.id:
        raise HTTPException(404, "No such attempt")
    return att


def _finalize_if_expired(db: Session, att: ExamAttempt) -> bool:
    if att.status == "in_progress" and utcnow() > att.deadline_at + GRACE:
        _score(db, att, auto=True)
        return True
    return att.status != "in_progress"


@router.get("/attempts/{attempt_id}")
def get_attempt(attempt_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    att = _get(db, user, attempt_id)
    _finalize_if_expired(db, att)
    qs = {q.id: q for q in db.scalars(select(Question).where(Question.id.in_(att.question_ids)))}
    base = {"id": att.id, "exam_key": att.exam_key, "status": att.status, "answers": att.answers,
            "flagged": att.flagged, "deadline_at": att.deadline_at.isoformat() + "Z",
            "server_now": utcnow().isoformat() + "Z",
            "remaining_seconds": max(0, int((att.deadline_at - utcnow()).total_seconds())),
            "disclaimer": DISCLAIMER}
    if att.status == "in_progress":
        base["questions"] = [public_question(qs[i]) for i in att.question_ids]   # no answers, no hints
    else:
        base["questions"] = [full_question(qs[i]) for i in att.question_ids]
        base["result"] = att.result
    return base


@router.put("/attempts/{attempt_id}/answer")
def save_answer(attempt_id: int, body: SaveIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    att = _get(db, user, attempt_id)
    if _finalize_if_expired(db, att):
        raise HTTPException(409, "Time is up: the exam was submitted automatically.")
    if body.question_id not in att.question_ids:
        raise HTTPException(400, "Question not in this exam")
    answers = dict(att.answers)
    answers[body.question_id] = sorted(set(body.selected))
    att.answers = answers
    if body.flagged is not None:
        flagged = set(att.flagged)
        (flagged.add if body.flagged else flagged.discard)(body.question_id)
        att.flagged = sorted(flagged)
    db.commit()
    return {"ok": True, "remaining_seconds": max(0, int((att.deadline_at - utcnow()).total_seconds()))}


@router.post("/attempts/{attempt_id}/submit")
def submit(attempt_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    att = _get(db, user, attempt_id)
    if att.status == "in_progress":
        _score(db, att, auto=False)
    return get_attempt(attempt_id, user, db)


def _score(db: Session, att: ExamAttempt, auto: bool) -> None:
    qs = {q.id: q for q in db.scalars(select(Question).where(Question.id.in_(att.question_ids)))}
    domains = {d.id: d for d in db.scalars(select(Domain))}
    dom = defaultdict(lambda: [0, 0])
    obj = defaultdict(lambda: [0, 0])
    correct = 0
    for qid in att.question_ids:
        q = qs[qid]
        sel = att.answers.get(qid, [])
        ok = is_correct(q, sel)
        correct += ok
        dom[q.domain_id][0] += ok
        dom[q.domain_id][1] += 1
        obj[q.objective_id][0] += ok
        obj[q.objective_id][1] += 1
        db.add(Attempt(user_id=att.user_id, question_id=qid, selected=sel, is_correct=ok,
                       context=f"mock:{att.id}"))
    end = min(utcnow(), att.deadline_at)
    domain_scores = {str(d): {"name": domains[d].name, "weight": domains[d].weight, "correct": c, "total": t,
                              "percent": round(c / t, 3)} for d, (c, t) in sorted(dom.items())}
    weak = sorted(((o, c / t, t) for o, (c, t) in obj.items() if c / t < 0.6), key=lambda x: x[1])
    titles = {o.id: o.title for o in db.scalars(select(Objective))}
    weak_ids = [o for o, _, _ in weak]
    lessons = [l for l in db.scalars(select(Lesson).order_by(Lesson.day, Lesson.order))
               if set(l.objectives) & set(weak_ids)]
    pct = correct / len(att.question_ids)
    weakest = min(v["percent"] for v in domain_scores.values())
    if pct >= 0.8 and weakest >= 0.65:
        verdict = "Strong result. Confirm with another fresh mock before booking the exam."
    elif pct >= 0.72:
        verdict = "Borderline-to-good. Revise the weak objectives below, then take another mock."
    else:
        verdict = "Not yet exam-ready on this evidence. Study the recommended lessons and retake later."
    att.result = {
        "correct": correct, "total": len(att.question_ids), "percent": round(pct, 3),
        "unanswered": sum(1 for q in att.question_ids if not att.answers.get(q)),
        "domain_scores": domain_scores,
        "weak_objectives": [{"id": o, "title": titles.get(o, ""), "percent": round(p, 2), "questions": t}
                            for o, p, t in weak],
        "recommended_lessons": [{"slug": l.slug, "title": l.title, "day": l.day} for l in lessons],
        "time_used_seconds": int((end - att.started_at).total_seconds()),
        "auto_submitted": auto, "verdict": verdict, "scaled_pass_reference": SCALED_PASS_REFERENCE,
        "disclaimer": DISCLAIMER,
    }
    att.status = "submitted"
    att.submitted_at = utcnow()
    db.commit()
