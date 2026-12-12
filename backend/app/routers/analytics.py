"""Learning dashboard and readiness report. All numbers come from the learner's real activity."""
from collections import defaultdict
from datetime import date, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..db import get_db
from ..models import Attempt, Completion, Day, Domain, ExamAttempt, Lesson, Objective, Question, StudyDay, User
from ..readiness import readiness_label

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


def streak(days: set[date]) -> int:
    d, n = date.today(), 0
    if d not in days:            # today not studied yet: streak continues from yesterday
        d -= timedelta(days=1)
    while d in days:
        n += 1
        d -= timedelta(days=1)
    return n


@router.get("/dashboard")
def dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    lessons = db.scalars(select(Lesson)).all()
    days_all = db.scalars(select(Day)).all()
    comps = db.scalars(select(Completion).where(Completion.user_id == user.id)).all()
    done = defaultdict(set)
    for c in comps:
        done[c.kind].add(c.ref)
    passed_days = {c.ref for c in comps if c.kind == "day_assessment" and c.data.get("passed")}
    total_units = len(lessons) + sum(1 for d in days_all if d.lab) + len(days_all)
    done_units = len(done["lesson"] & {l.slug for l in lessons}) + len(done["lab"]) + len(passed_days)

    study = db.scalars(select(StudyDay).where(StudyDay.user_id == user.id)).all()
    study_by_day = {s.day: s.seconds for s in study}
    last14 = [{"date": (date.today() - timedelta(days=i)).isoformat(),
               "minutes": round(study_by_day.get(date.today() - timedelta(days=i), 0) / 60)} for i in range(13, -1, -1)]

    attempts = db.execute(select(Attempt, Question.domain_id, Question.objective_id).join(
        Question, Question.id == Attempt.question_id).where(Attempt.user_id == user.id).order_by(Attempt.id)).all()
    dom_acc = defaultdict(lambda: [0, 0])
    obj_acc = defaultdict(lambda: [0, 0])
    latest = {}
    for a, dom_id, obj_id in attempts:
        latest[a.question_id] = (a.is_correct, dom_id, obj_id)
    # Accuracy uses the most recent 200 answers to reflect current knowledge, not week-1 mistakes.
    recent = attempts[-200:]
    for a, dom_id, obj_id in recent:
        dom_acc[dom_id][0] += a.is_correct
        dom_acc[dom_id][1] += 1
        obj_acc[obj_id][0] += a.is_correct
        obj_acc[obj_id][1] += 1

    domains = db.scalars(select(Domain).order_by(Domain.id)).all()
    dom_rows = []
    for d in domains:
        d_lessons = [l for l in lessons if l.domain_id == d.id]
        c, t = dom_acc[d.id]
        dom_rows.append({"id": d.id, "name": d.name, "weight": d.weight,
                         "lessons_done": sum(1 for l in d_lessons if l.slug in done["lesson"]),
                         "lessons_total": len(d_lessons), "answered": t,
                         "accuracy": round(c / t, 3) if t else None})

    # Weighted accuracy: only if every domain has >= 8 recent answers
    weighted, evidence = None, sum(r["answered"] for r in dom_rows)
    if all(r["answered"] >= 8 for r in dom_rows):
        weighted = sum(r["accuracy"] * r["weight"] for r in dom_rows) / sum(r["weight"] for r in dom_rows)
    mocks = db.scalars(select(ExamAttempt).where(ExamAttempt.user_id == user.id,
                                                 ExamAttempt.status == "submitted").order_by(ExamAttempt.id)).all()
    mock_pcts = [m.result["percent"] for m in mocks]
    best_two = sum(sorted(mock_pcts)[-2:]) / 2 if len(mock_pcts) >= 2 else None
    weakest = min((r["accuracy"] for r in dom_rows if r["accuracy"] is not None), default=None)
    titles = {o.id: o.title for o in db.scalars(select(Objective))}
    weak_objs = sorted(((o, c / t, t) for o, (c, t) in obj_acc.items() if t >= 3 and c / t < 0.65),
                       key=lambda x: x[1])[:8]

    quiz_history = defaultdict(lambda: [0, 0])
    for a, _, _ in attempts:
        k = a.created_at.date().isoformat()
        quiz_history[k][0] += a.is_correct
        quiz_history[k][1] += 1
    next_day = next((d.id for d in sorted(days_all, key=lambda d: d.id)
                     if not (set(d.lesson_slugs) <= done["lesson"] and str(d.id) in passed_days)), 14)
    return {
        "user": {"name": user.name, "daily_minutes": user.daily_minutes, "experience_level": user.experience_level,
                 "resume_path": user.resume_path},
        "completion_percent": round(100 * done_units / total_units) if total_units else 0,
        "units": {"done": done_units, "total": total_units},
        "streak_days": streak({d for d, s in study_by_day.items() if s >= 60}),
        "study_minutes_total": round(sum(study_by_day.values()) / 60),
        "study_last14": last14,
        "domains": dom_rows,
        "questions_answered": len(latest),
        "overall_accuracy": round(sum(1 for v in latest.values() if v[0]) / len(latest), 3) if latest else None,
        "quiz_history": [{"date": k, "correct": c, "total": t} for k, (c, t) in sorted(quiz_history.items())][-30:],
        "mocks": [{"id": m.id, "exam_key": m.exam_key, "percent": m.result["percent"],
                   "date": m.submitted_at.date().isoformat() if m.submitted_at else ""} for m in mocks],
        "weak_objectives": [{"id": o, "title": titles.get(o, ""), "accuracy": round(p, 2), "answered": t}
                            for o, p, t in weak_objs],
        "readiness": readiness_label(weighted, evidence, len(mocks), best_two, weakest),
        "weighted_accuracy": round(weighted, 3) if weighted is not None else None,
        "next_day": next_day,
    }
