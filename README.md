# Claude Architect Prep — CCAR-F in 14 days

A self-hosted learning and exam-preparation platform for the **Claude Certified Architect – Foundations (CCAR-F)**
exam: a 14-day plan (about 2 hours a day), 40 lessons mapped to all 30 task statements, 11 hands-on labs,
6 end-to-end projects, 511 original practice questions, 4 fixed + 1 randomised timed mock exams, 152 spaced-repetition
flashcards, a revision centre, progress analytics, an AI tutor and an admin CMS.

> **Honest note.** No course can guarantee a passing score. This platform measures your preparation and shows your gaps.
> The official exam reports a *scaled* score (720/1000 is the published pass reference); our percentages are raw and
> are never converted to that scale, because the conversion is not published.

## Quick start

```bash
cd backend
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload            # first start creates data/app.db and loads all content
```
Open http://127.0.0.1:8000 and create an account. The **first account becomes the administrator** unless you set
`ADMIN_EMAILS`.

AI tutor (optional; everything else works without it): give the **server** a Claude credential —
```bash
ant auth login          # browser sign-in to a Claude Console account; or set ANTHROPIC_API_KEY in the server's environment
```
The browser never receives the credential; all Claude calls are made by `backend/app/routers/tutor.py`.

### Windows

Use Python 3.11+ from python.org (tick "Add python.exe to PATH"), then in PowerShell:
```powershell
cd backend
py -m venv .venv; .\.venv\Scripts\Activate.ps1   # if blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```
All file and process I/O is explicitly UTF-8, so the app, tests and labs do not depend on the Windows code page.
Two lab files call `python3`, which Windows usually lacks: in `labs/projects/mcp_db_assistant/.mcp.json` and in the hook
commands of `labs/**/.claude/settings.json`, change `python3` to `python` (or `py`) when you try them with Claude Code
on Windows; the tests accept `python3`, `python` or `py`.

## Configuration (environment variables)

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `sqlite:///data/app.db` | Any SQLAlchemy URL, e.g. a Postgres/Supabase connection string |
| `JWT_SECRET` | random, stored in `data/.jwt_secret` | Signing key for login tokens — set it explicitly in production |
| `JWT_TTL_HOURS` | `168` | Login lifetime |
| `ADMIN_EMAILS` | empty | Comma-separated e-mails that become admins on registration |
| `ANTHROPIC_API_KEY` | — | Tutor credential (alternatively an `ant auth login` profile on the server) |
| `TUTOR_MODEL` / `TUTOR_EFFORT` | `claude-opus-5-5` / `medium` | Tutor model and effort level |
| `CONTENT_DIR`, `FRONTEND_DIR`, `DATA_DIR` | repo folders | Relocate content, static files, data |

## What is where

```
content/      blueprint.json (domains, weights, task statements) · days.json (14-day plan) · lessons/*.md (40)
              questions/*.txt (511, readable format: questions/FORMAT.md) · flashcards.json · revision/*.md · projects.json
backend/      FastAPI + SQLAlchemy API, seeding and validation, tests (backend/tests)
frontend/     single-page app (no build step): index.html, app.js, styles.css — desktop and mobile
labs/         common/ (online/offline client) · daily/ (11 labs) · projects/ (6 projects) · run_all_checks.py
docs/         ARCHITECTURE.md — design, database schema, content pipeline, exam engine
```

## Checks

```bash
cd backend && python -m app.seed --check        # content validation: days 14, lessons 40, questions 511, flashcards 152
cd backend && python -m pytest -q               # 45 API tests (auth, content coverage, exams, flashcards, tutor, admin)
python labs/run_all_checks.py                   # 11 offline labs + 6 project test suites (69 tests)
```
Labs and projects run **offline** (scripted, deterministic, no key) with `--offline`, or **online** against real Claude
after `ant auth login`. Offline runs test your control flow — loops, gates, retries, validation — not model quality;
numbers printed offline are labelled as simulations.

## Content accuracy

- Every lesson and objective shows a *last reviewed* date (currently 2026-12-12). Admins edit lessons, questions,
  objectives and domain weights in **Admin**; edits are validated (required lesson sections, ≥4 options, valid answer keys).
- **Task statement wording must be verified.** The official exam guide page (anthropic-partners.skilljar.com) was not
  reachable from the build environment, so task statements are paraphrased from the publicly described guide and
  marked as such in `content/blueprint.json` (`source_note`). Compare them with the current official guide and update
  them in Admin → Objectives.
- Code follows the SDK versions verified while building: `anthropic` 2.x, `mcp` 2.x (`MCPServer`, `ToolError`),
  `claude-agent-sdk` 0.2.x, Claude Code CLI 2.1. Lessons note where APIs changed (for example `FastMCP` → `MCPServer`).
- All questions are original, written from the published objectives. None are copied from the real exam.

## Production notes

Set `JWT_SECRET` and `ADMIN_EMAILS`, use Postgres via `DATABASE_URL`, run behind HTTPS (e.g. `uvicorn` behind a reverse
proxy), and keep the Anthropic credential in the server's secret store. See `docs/ARCHITECTURE.md` for why this uses a
no-build SPA and built-in JWT auth instead of Next.js and a hosted auth provider, and how to swap them.
