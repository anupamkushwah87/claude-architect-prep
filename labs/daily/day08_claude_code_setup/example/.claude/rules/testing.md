---
paths:
  - "tests/**/*.py"
  - "**/test_*.py"
---
# Testing conventions
- Use pytest fixtures from `tests/conftest.py`; never hit the real database.
- One behaviour per test; name tests `test_<unit>_<behaviour>`.
