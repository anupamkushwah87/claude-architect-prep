# Phase 1 — Architecture & Database Schema

## 1. Goals that drive the design

| Requirement | Design decision |
|---|---|
| Content must be accurate and easy to update when the exam guide changes | All learning content lives in plain files under `content/` (Markdown lessons, JSON blueprint, a readable question format). It is loaded into the database by `backend/app/seed.py`. Admins can also edit in the browser (Admin page). |
| Every lesson must map to an official objective | `content/blueprint.json` is the single list of domains + task statements. Lessons and questions reference objective IDs (`1.1`, `2.3`…). A coverage endpoint and an automated test fail if any objective has no lesson or too few questions. |
| No secrets in the browser | The browser only talks to our FastAPI backend. The Anthropic key is read on the server (env var / `ant auth login` profile). |
| Answers must not leak before the learner answers | Question payloads sent to the browser never contain `correct`, explanations or traps until the learner submits an answer (practice) or submits the exam (mock). |
| Timed exams must be honest | The server stores `deadline_at`; any request after the deadline auto-submits the attempt. The client timer is only a display. |
| Readiness must be honest | Raw percentages are never converted to the 720/1000 scaled score. Readiness needs minimum sample sizes and says "not enough data" otherwise. |

## 2. Components

```
 Browser (SPA: frontend/index.html + app.js + styles.css, no build step)
     │  HTTPS + JSON, Bearer JWT
     ▼
 FastAPI backend (backend/app)
   ├─ routers/auth.py         register / login / me / settings
   ├─ routers/content.py      domains, objectives, days, lessons, labs, projects, revision
   ├─ routers/practice.py     question bank, answer checking, lesson & day quizzes, bookmarks
   ├─ routers/exams.py        mock exam engine (start / autosave / submit / review)
   ├─ routers/flashcards.py   SM-2 spaced repetition
   ├─ routers/progress.py     lesson/lab completion, study-time heartbeat, resume point
   ├─ routers/analytics.py    dashboard + readiness report
   ├─ routers/tutor.py        AI tutor → Anthropic Messages API (server side only)
   └─ routers/admin.py        content CRUD, coverage report, reseed
     │ SQLAlchemy 2.x
     ▼
 Database: SQLite by default (zero setup). Set DATABASE_URL=postgresql+psycopg://… for
 PostgreSQL / Supabase Postgres — the schema is portable (no SQLite-only types).
     ▲
 content/ (source of truth files) ── seed.py ──┘
 labs/     (runnable Python labs + 6 projects; offline "fake Claude" mode for practice)
```

### Why a no-build SPA instead of Next.js?
The brief *suggested* React/Next.js + Supabase Auth. I chose a single FastAPI process that also serves a
dependency-free JavaScript SPA because: (1) learners can run the whole platform with `pip install` +
one command, (2) there is no Node toolchain to break, (3) every feature (timer, tabs, charts as SVG,
spaced repetition) works the same. Auth is a standard JWT implementation; swapping to Supabase Auth
only touches `backend/app/auth.py` (`get_current_user` would verify a Supabase JWT instead).

## 3. Database schema

| Table | Key columns | Purpose |
|---|---|---|
| `users` | id, email (unique), name, password_hash (PBKDF2-SHA256), is_admin, experience_level, daily_minutes, resume_path, created_at | Learner accounts + preferences |
| `domains` | id (1–5), name, weight, summary | Exam domains |
| `objectives` | id (`"1.1"`), domain_id, title, knowledge (JSON list), skills (JSON list), last_reviewed, source_note | Official task statements |
| `days` | id (1–14), title, focus, objectives (JSON), lesson_slugs (JSON), lab (JSON), revision_md, plan_md | 14-day roadmap |
| `lessons` | slug, title, day, domain_id, objectives (JSON), subtopics (JSON), minutes, body_md, docs (JSON), last_reviewed, admin_edited | Topic pages |
| `questions` | id (`"D1-001"`), domain_id, objective_id, difficulty, qtype (`single`/`multi`), scenario, stem, options (JSON: key/text/why), correct (JSON list), explanation, trap, active, admin_edited | Question bank |
| `flashcards` | id, deck, front, back, domain_id | Flashcard decks |
| `attempts` | id, user_id, question_id, selected (JSON), is_correct, context, created_at | Every answered question (practice, quizzes, exams) |
| `completions` | id, user_id, kind (`lesson`/`lab`/`day_assessment`/`project`), ref, data (JSON), created_at | Completion tracking |
| `bookmarks` | id, user_id, kind, ref, note | Saved lessons/questions |
| `exam_attempts` | id, user_id, exam_key, question_ids (JSON), answers (JSON), flagged (JSON), started_at, deadline_at, submitted_at, status, result (JSON) | Mock exams |
| `card_states` | user_id, card_id, ease, interval_days, reps, due_at | SM-2 state |
| `study_days` | user_id, day (date), seconds | Study time + streaks |
| `tutor_messages` | id, user_id, role, content, created_at | Tutor history |

## 4. Content pipeline

1. Edit files in `content/` (or use the Admin page).
2. `python -m app.seed` validates and loads them. Validation rejects: lessons missing any of the nine
   required sections, questions without an explanation/trap/per-option rationale, objectives not in the
   blueprint, duplicate IDs.
3. Rows edited in the Admin UI are flagged `admin_edited` and are not overwritten by a normal reseed
   (`--force` overwrites).

## 5. Mock exam engine

* 60 questions, 120 minutes, domain quotas from the blueprint weights (16/11/12/12/9).
* Mocks 1–4 are fixed, **disjoint** question sets (seeded selection) so that four mocks never repeat a
  question. "Random mock" draws fresh questions, preferring ones the learner has not answered yet.
* Questions are grouped by scenario, as in the published exam format.
* Answers autosave; the server auto-submits after the deadline.
* Results: raw score, per-domain score, per-objective weak areas, time used, recommended lessons and an
  honest readiness statement. The 720/1000 scaled pass mark is shown as a reference only.
