---
slug: iterative-refinement
title: Iterative refinement techniques
day: 10
domain: 3
objectives: ["3.5"]
subtopics: ["Concrete input/output examples", "Test-driven iteration", "Interview pattern", "Sequential vs batched feedback", "Automated development tasks"]
minutes: 25
last_reviewed: 2026-12-12
docs: ["https://code.claude.com/docs/en/best-practices", "https://docs.claude.com/en/docs/build-with-claude/prompt-engineering/overview"]
---
## Simple explanation

If you tell a tailor "make it fit better", you'll go back and forth for weeks. If you say "take in 2 cm at the waist, shorten sleeves by 1 cm", you'll be done in one visit.

Iterative refinement with Claude works the same way: give **concrete examples**, **measurable checks** (tests), and when the requirements are fuzzy, let Claude **interview you** first.

## Learn

### Techniques

| Technique | How | Why it works |
|---|---|---|
| **Concrete input/output examples** | "Input `'3 Mar 2025'` → output `'2025-03-03'`; input `''` → `None`" | Removes ambiguity that prose leaves |
| **Test-driven iteration** | Write/share failing tests first; ask Claude to make them pass; iterate on failures | Objective feedback signal; prevents "looks right" answers |
| **Interview pattern** | "Before writing code, ask me questions about edge cases and constraints" | Surfaces hidden requirements early |
| **Specific feedback** | Point to the exact line/behaviour and the expected result | Avoids vague cycles |
| **Batch vs sequential** | Interacting issues in **one** message; independent issues **one at a time** | Interacting fixes need joint reasoning; independent ones stay focused |

### Example of a weak vs strong refinement message

Weak: "The CSV parser is still buggy, fix it."

Strong: "`test_quoted_commas` fails: input `a,"b,c",d` should give `['a','b,c','d']` but gives `['a','"b','c"','d']`. Fix the tokenizer only; keep the public API unchanged. Run `pytest tests/test_csv.py -q` and show the result."

### Loop

1. Define success (tests/examples). 2. Ask for implementation. 3. Run checks. 4. Feed back exact failures. 5. Repeat until green. 6. Refactor with tests still green.

## Real-world example

**Automated development task — date normalisation.** A data team needs a function to normalise 14 legacy date formats. The first attempt from a prose description handles 9. They paste a table of 20 input/output examples (including empty strings and invalid dates) and turn it into parametrised tests. Two iterations later all 20 pass. They add three newly discovered formats as new test rows — Claude fixes them without breaking the others.

## Architecture

```
  requirements fuzzy? ──yes──▶ interview: Claude asks questions ─▶ examples table
                                                                      │
  examples ─▶ failing tests ─▶ Claude implements ─▶ run tests ─▶ failures (exact output) ─┐
                                      ▲                                                  │
                                      └──────────────── specific feedback ◀──────────────┘
  green ─▶ refactor (tests stay green) ─▶ done
```

## Python code

Example-driven tests that make each refinement round objective:

```python
# tests/test_normalize_date.py
import pytest
from app.dates import normalize_date

CASES = [
    ("3 Mar 2025", "2025-03-03"),
    ("2025/03/03", "2025-03-03"),
    ("03-03-2025", "2025-03-03"),     # DD-MM-YYYY per the business rule from the interview
    ("1741000000", "2025-03-03"),     # Unix seconds (UTC)
    ("", None),                        # empty -> None, never an exception
    ("31 Feb 2025", None),             # impossible date -> None
]

@pytest.mark.parametrize("raw,expected", CASES)
def test_normalize_date(raw, expected):
    assert normalize_date(raw) == expected
```

Then in Claude Code: *"Make all cases in tests/test_normalize_date.py pass. Don't change the tests. After each change run `pytest tests/test_normalize_date.py -q` and show only failing cases."*

## Hands-on exercise

Pick a small function from `labs/projects/claude_code_workflow/sample_app`. Write 6 input/output examples including two edge cases, convert them into a parametrised test, and write the exact refinement message you would send when 2 cases fail.

## Common mistakes

- Vague feedback ("still wrong").
- Sending ten unrelated fixes in one message → shallow fixes; or splitting tightly coupled issues → contradictory patches.
- No tests, so "done" is judged by eye.
- Letting Claude change the tests to make them pass.

## Exam tips

- Ambiguous transformation requirements → provide **concrete input/output examples**.
- Need an objective signal → **test-driven iteration**.
- Unclear requirements up front → **interview pattern**.
- Interacting issues together; independent ones sequentially.

## Summary

Refine with concrete examples, failing tests and precise feedback; use the interview pattern when requirements are unclear; group interacting issues and separate independent ones. Tests turn subjective iteration into an objective loop.

**Knowledge check:** Two bugs are independent. One message or two? (Two, sequentially — keeps each fix focused.)
