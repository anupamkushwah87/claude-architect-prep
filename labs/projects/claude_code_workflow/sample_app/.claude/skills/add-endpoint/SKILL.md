---
name: add-endpoint
description: Add a new order API handler in app/api with input validation, pricing via app/pricing.py and parametrised tests. Use when the user asks for a new endpoint, handler or API operation in this service.
allowed-tools: Read, Grep, Glob, Edit, Write, Bash(python -m pytest:*)
argument-hint: "<handler_name> <short description>"
---
# Add an endpoint: $ARGUMENTS

1. Read `app/api/CLAUDE.md` and `app/api/orders.py` to copy the handler shape `(payload) -> (status, body)`.
2. Write the tests first in `tests/test_orders.py`: one success case, one case per invalid field.
3. Implement the handler. All money maths goes through `app.pricing`; use `pricing.CURRENCY`.
4. Run `python -m pytest -q` and fix failures. Do not weaken a test to make it pass.
5. Summarise: new handler signature, validation rules, test names.
