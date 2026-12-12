# Orders service

## Commands
- Install: `pip install -r requirements.txt`
- Run tests: `pytest -q` (run before every commit)
- Lint: `ruff check .`

## Architecture
FastAPI app in `app/`; HTTP handlers in `app/api/`, business logic in `app/services/`, SQL migrations in `db/migrations/`.
See @docs/architecture.md for data flow.

## Conventions
- Business logic never lives in API handlers.
- Money is `Decimal`, never `float`.
- Every new endpoint gets a test in `tests/api/`.

Testing details live in `.claude/rules/testing.md` (loaded only for test files).
