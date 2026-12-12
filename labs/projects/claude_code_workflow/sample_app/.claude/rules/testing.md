---
paths:
  - "tests/**/*.py"
---
# Test conventions (loaded only when Claude works on test files)

- Use pytest with `@pytest.mark.parametrize` for input/output tables; include at least one edge case.
- Lay tests out as Arrange / Act / Assert.
- Money values in tests are strings passed to `Decimal`, never floats.
- A bug fix starts with a failing test that reproduces it.
