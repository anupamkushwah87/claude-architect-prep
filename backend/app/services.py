"""Shared helpers: question serialisation, grading, deterministic selection."""
import random
from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Attempt, Question
from .render import md


def public_question(q: Question) -> dict:
    """What the browser may see BEFORE answering: no correct keys, no rationale."""
    return {
        "id": q.id, "domain_id": q.domain_id, "objective_id": q.objective_id,
        "difficulty": q.difficulty, "qtype": q.qtype, "scenario": q.scenario,
        "stem_html": md(q.stem),
        "select_count": len(q.correct) if q.qtype == "multi" else 1,
        "options": [{"key": o["key"], "html": md(o["text"])} for o in q.options],
    }


def full_question(q: Question) -> dict:
    data = public_question(q)
    data.update({
        "correct": q.correct,
        "options": [{"key": o["key"], "html": md(o["text"]), "why_html": md(o["why"]),
                     "is_correct": o["key"] in q.correct} for o in q.options],
        "explanation_html": md(q.explanation),
        "trap_html": md(q.trap),
    })
    return data


def is_correct(q: Question, selected: list[str]) -> bool:
    return sorted(set(selected or [])) == sorted(set(q.correct))


def answered_map(db: Session, user_id: int) -> dict[str, bool]:
    """question_id -> was the LATEST attempt correct?"""
    rows = db.execute(select(Attempt.question_id, Attempt.is_correct)
                      .where(Attempt.user_id == user_id).order_by(Attempt.id)).all()
    out = {}
    for qid, ok in rows:
        out[qid] = ok
    return out


def pick_balanced(questions: list[Question], n: int, seed: int | str, prefer_unseen: set[str] | None = None,
                  key=lambda q: q.objective_id) -> list[Question]:
    """Pick n questions spread evenly across groups (objectives by default), deterministic for a seed."""
    rng = random.Random(seed)
    groups: dict[str, list[Question]] = defaultdict(list)
    for q in sorted(questions, key=lambda q: q.id):
        groups[key(q)].append(q)
    for g in groups.values():
        rng.shuffle(g)
        if prefer_unseen:
            g.sort(key=lambda q: q.id not in prefer_unseen)  # unseen first (stable sort keeps shuffle)
    picked, names = [], sorted(groups)
    while len(picked) < n and any(groups.values()):
        for name in names:
            if groups[name] and len(picked) < n:
                picked.append(groups[name].pop(0))
    return picked
