"""Read-only learning content: blueprint, days, lessons, labs, projects, revision notes."""
import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..config import CONTENT_DIR, ROOT
from ..db import get_db
from ..models import Bookmark, Completion, Day, Domain, Lesson, Objective, Question, User
from ..render import lesson_sections, md

router = APIRouter(prefix="/api", tags=["content"])
LABS_DIR = ROOT / "labs"


def _done(db: Session, user_id: int, kind: str) -> set[str]:
    return {r for (r,) in db.execute(select(Completion.ref).where(Completion.user_id == user_id,
                                                                    Completion.kind == kind))}


def lesson_meta(l: Lesson, done: set[str] | None = None) -> dict:
    return {"slug": l.slug, "title": l.title, "day": l.day, "domain_id": l.domain_id,
            "objectives": l.objectives, "subtopics": l.subtopics, "minutes": l.minutes,
            "last_reviewed": l.last_reviewed, "completed": bool(done and l.slug in done)}


@router.get("/blueprint")
def blueprint(db: Session = Depends(get_db)):
    q_counts = dict(db.execute(select(Question.objective_id, func.count()).where(Question.active)
                               .group_by(Question.objective_id)).all())
    lessons = db.scalars(select(Lesson)).all()
    out = []
    for d in db.scalars(select(Domain).order_by(Domain.id)):
        objs = db.scalars(select(Objective).where(Objective.domain_id == d.id).order_by(Objective.id)).all()
        out.append({"id": d.id, "name": d.name, "weight": d.weight, "summary": d.summary,
                    "objectives": [{"id": o.id, "title": o.title, "knowledge": o.knowledge, "skills": o.skills,
                                    "last_reviewed": o.last_reviewed, "source_note": o.source_note,
                                    "question_count": q_counts.get(o.id, 0),
                                    "lessons": [{"slug": l.slug, "title": l.title} for l in lessons
                                                if o.id in l.objectives]} for o in objs]})
    return out


@router.get("/days")
def days(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    done_lessons = _done(db, user.id, "lesson")
    done_labs = _done(db, user.id, "lab")
    assessed = {c.ref: c.data for c in db.scalars(select(Completion).where(
        Completion.user_id == user.id, Completion.kind == "day_assessment"))}
    out = []
    for d in db.scalars(select(Day).order_by(Day.id)):
        n_done = sum(1 for s in d.lesson_slugs if s in done_lessons)
        lab_done = str(d.id) in done_labs
        assess = assessed.get(str(d.id))
        parts = len(d.lesson_slugs) + 2
        finished = n_done + int(lab_done) + int(bool(assess and assess.get("passed")))
        out.append({"id": d.id, "title": d.title, "focus": d.focus, "objectives": d.objectives,
                    "lessons_total": len(d.lesson_slugs), "lessons_done": n_done, "lab_done": lab_done,
                    "assessment": assess, "percent": round(100 * finished / parts)})
    return out


@router.get("/days/{day_id}")
def day_detail(day_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    d = db.get(Day, day_id)
    if not d:
        raise HTTPException(404, "No such day")
    done = _done(db, user.id, "lesson")
    lessons = {l.slug: l for l in db.scalars(select(Lesson).where(Lesson.slug.in_(d.lesson_slugs)))}
    assess = db.scalar(select(Completion).where(Completion.user_id == user.id,
                                                Completion.kind == "day_assessment", Completion.ref == str(day_id)))
    return {"id": d.id, "title": d.title, "focus": d.focus, "objectives": d.objectives,
            "lessons": [lesson_meta(lessons[s], done) for s in d.lesson_slugs if s in lessons],
            "lab": d.lab, "lab_done": str(d.id) in _done(db, user.id, "lab"),
            "plan_html": md(d.plan_md), "revision_html": md(d.revision_md),
            "assessment": assess.data if assess else None,
            "minutes_budget": user.daily_minutes}


@router.get("/lessons")
def lessons(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    done = _done(db, user.id, "lesson")
    return [lesson_meta(l, done) for l in db.scalars(select(Lesson).order_by(Lesson.day, Lesson.order))]


@router.get("/lessons/{slug}")
def lesson(slug: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    l = db.get(Lesson, slug)
    if not l:
        raise HTTPException(404, "No such lesson")
    ordered = db.scalars(select(Lesson).order_by(Lesson.day, Lesson.order)).all()
    idx = [x.slug for x in ordered].index(slug)
    objs = db.scalars(select(Objective).where(Objective.id.in_(l.objectives))).all()
    bookmarked = db.scalar(select(Bookmark).where(Bookmark.user_id == user.id, Bookmark.kind == "lesson",
                                                  Bookmark.ref == slug)) is not None
    data = lesson_meta(l, _done(db, user.id, "lesson"))
    data.update({
        "sections": lesson_sections(l.body_md), "docs": l.docs, "bookmarked": bookmarked,
        "objective_details": [{"id": o.id, "title": o.title} for o in objs],
        "prev": ordered[idx - 1].slug if idx > 0 else None,
        "next": ordered[idx + 1].slug if idx + 1 < len(ordered) else None,
    })
    return data


def _safe_lab_path(rel: str) -> Path:
    p = (ROOT / rel).resolve()
    if not p.is_relative_to(LABS_DIR.resolve()) or not p.is_file():
        raise HTTPException(404, "File not found")
    return p


@router.get("/labs")
def labs(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    done = _done(db, user.id, "lab")
    return [{"day": d.id, "done": str(d.id) in done, **d.lab}
            for d in db.scalars(select(Day).order_by(Day.id)) if d.lab]


@router.get("/source")
def source(path: str, user: User = Depends(get_current_user)):
    p = _safe_lab_path(path)
    return {"path": path, "content": p.read_text(encoding="utf-8")}


def _projects() -> list[dict]:
    return json.loads((CONTENT_DIR / "projects.json").read_text(encoding="utf-8"))


@router.get("/projects")
def projects(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    done = _done(db, user.id, "project")
    return [{**p, "done": p["slug"] in done} for p in _projects()]


@router.get("/projects/{slug}")
def project(slug: str, user: User = Depends(get_current_user)):
    p = next((p for p in _projects() if p["slug"] == slug), None)
    if not p:
        raise HTTPException(404, "No such project")
    folder = (ROOT / p["path"]).resolve()
    files = sorted(f.relative_to(ROOT).as_posix() for f in folder.rglob("*")
                   if f.is_file() and "__pycache__" not in f.parts and not f.name.endswith((".db", ".pyc")))
    return {**p, "readme_html": md((folder / "README.md").read_text(encoding="utf-8")), "files": files}


@router.get("/revision")
def revision_list(user: User = Depends(get_current_user)):
    items = []
    for f in sorted((CONTENT_DIR / "revision").glob("*.md")):
        first = f.read_text(encoding="utf-8").splitlines()[0].lstrip("# ").strip()
        items.append({"name": f.stem, "title": first})
    return items


@router.get("/revision/{name}")
def revision_doc(name: str, user: User = Depends(get_current_user)):
    f = CONTENT_DIR / "revision" / f"{name}.md"
    if "/" in name or ".." in name or not f.is_file():
        raise HTTPException(404, "Not found")
    return {"name": name, "html": md(f.read_text(encoding="utf-8"))}
