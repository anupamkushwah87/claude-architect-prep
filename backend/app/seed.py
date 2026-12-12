"""Load content/ into the database.

    python -m app.seed            # upsert; keeps rows edited in the Admin UI
    python -m app.seed --force    # overwrite everything from files
    python -m app.seed --check    # validate content only, write nothing
"""
import sys
from datetime import date

from sqlalchemy.orm import Session

from .config import CONTENT_DIR
from .content_loader import load_all
from .db import Base, SessionLocal, engine
from .models import Day, Domain, Flashcard, Lesson, Objective, Question


def seed(db: Session, force: bool = False) -> dict:
    data = load_all(CONTENT_DIR)
    today = date.today().isoformat()
    bp = data["blueprint"]
    for d in bp["domains"]:
        db.merge(Domain(id=d["id"], name=d["name"], weight=d["weight"], summary=d.get("summary", "")))
        for o in d["objectives"]:
            db.merge(Objective(id=o["id"], domain_id=d["id"], title=o["title"],
                               knowledge=o.get("knowledge", []), skills=o.get("skills", []),
                               last_reviewed=o.get("last_reviewed", bp.get("last_reviewed", today)),
                               source_note=bp.get("source_note", "")))
    for d in data["days"]:
        db.merge(Day(id=d["id"], title=d["title"], focus=d.get("focus", ""), objectives=d["objectives"],
                     lesson_slugs=d["lessons"], lab=d.get("lab", {}), plan_md=d.get("plan", ""),
                     revision_md=d.get("revision", "")))
    for i, l in enumerate(data["lessons"]):
        existing = db.get(Lesson, l["slug"])
        if existing and existing.admin_edited and not force:
            continue
        db.merge(Lesson(slug=l["slug"], title=l["title"], day=l["day"], order=l.get("order", i),
                        domain_id=l["domain"], objectives=l["objectives"], subtopics=l.get("subtopics", []),
                        minutes=l.get("minutes", 20), body_md=l["body_md"], docs=l.get("docs", []),
                        last_reviewed=l.get("last_reviewed", today), admin_edited=False))
    for q in data["questions"]:
        existing = db.get(Question, q["id"])
        if existing and existing.admin_edited and not force:
            continue
        db.merge(Question(id=q["id"], domain_id=int(q["objective"].split(".")[0]), objective_id=q["objective"],
                          difficulty=q["difficulty"], qtype=q["type"], scenario=q.get("scenario", ""),
                          stem=q["stem"], options=q["options"], correct=q["correct"],
                          explanation=q["explanation"], trap=q["trap"], active=True,
                          last_reviewed=q.get("reviewed", today), admin_edited=False))
    for c in data["flashcards"]:
        db.merge(Flashcard(id=c["id"], deck=c["deck"], front=c["front"], back=c["back"],
                           domain_id=c.get("domain", 0)))
    db.commit()
    return {k: len(v) for k, v in data.items() if isinstance(v, list)}


def ensure_seeded() -> None:
    """Create tables and seed on first start."""
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if db.query(Question).count() == 0:
            seed(db)


if __name__ == "__main__":
    if "--check" in sys.argv:
        print(f"Content OK: { {k: len(v) for k, v in load_all(CONTENT_DIR).items() if isinstance(v, list)} }")
        sys.exit(0)
    Base.metadata.create_all(engine)
    with SessionLocal() as s:
        print("Seeded:", seed(s, force="--force" in sys.argv))
