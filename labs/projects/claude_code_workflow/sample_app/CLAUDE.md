# Orders service — project memory

Small order-pricing service used to practise Claude Code configuration (Project 4).
Architecture and module map: @docs/architecture.md

## Commands
- Run tests: `python -m pytest -q` (from this folder). Run them after every change.
- Type of change → what to run: pricing logic → `tests/test_pricing.py`; API → `tests/test_orders.py`.

## Conventions
- Python 3.11+, standard library only in `app/`.
- Money is `decimal.Decimal`, never `float`. Round with `ROUND_HALF_UP` to 2 places at the edge (API output).
- All pricing goes through `app/pricing.py`. Do not compute discounts anywhere else.
- Currency code comes from `app.pricing.CURRENCY`; do not hard-code it.

## Boundaries
- Never edit files in `db/migrations/` that are already applied (001_init.sql); add a new numbered file.
- Never read or edit `.env*` files. Ask a human for secrets.
- Do not run `git push`; a human opens the PR.
