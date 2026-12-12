"""FastAPI application entry point.

    cd backend && uvicorn app.main:app --reload
    open http://127.0.0.1:8000
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import FRONTEND_DIR
from .routers import admin, analytics, auth, content, exams, flashcards, practice, progress, tutor
from .seed import ensure_seeded


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_seeded()
    yield


app = FastAPI(title="Claude Architect Prep", version="1.0.0", lifespan=lifespan)
for r in (auth, content, practice, exams, flashcards, progress, analytics, tutor, admin):
    app.include_router(r.router)


@app.get("/api/health")
def health():
    return {"ok": True}


app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


@app.get("/")
def index():
    return FileResponse(FRONTEND_DIR / "index.html")
