---
slug: path-rules
title: Path-specific rules for conditional conventions
day: 9
domain: 3
objectives: ["3.3"]
subtopics: ["Path-specific rules", ".claude/rules with paths frontmatter", "Glob patterns", "Rules vs directory CLAUDE.md"]
minutes: 25
last_reviewed: 2026-12-12
docs: ["https://code.claude.com/docs/en/memory"]
---
## Simple explanation

Some instructions matter only for certain kinds of files: "test files use the Arrange-Act-Assert layout", "SQL migrations must be reversible". Telling Claude these rules all the time is like reading the kitchen safety rules to people working in the accounting office — wasted attention.

**Path-specific rules** are notes that **appear only when Claude touches matching files**. The match is a **glob pattern** like `**/*.test.tsx` — "any file ending in `.test.tsx`, in any folder".

## Learn

### How it works

Create a Markdown file in `.claude/rules/` with YAML frontmatter listing `paths`:

```markdown
---
paths:
  - "**/*.test.tsx"
  - "**/*.test.ts"
---
# Frontend test conventions
- Use React Testing Library; query by role, not by test id.
- One behaviour per test; name tests "does X when Y".
- Never snapshot whole pages.
```

Rules **without** `paths` load like regular project memory (always). Rules **with** `paths` load only when Claude works with files matching those globs.

### Why not a directory CLAUDE.md?

| Convention location | Best tool |
|---|---|
| Lives in one directory subtree (`services/payments/**`) | Directory `CLAUDE.md` **or** a path rule |
| Spread across the codebase by file type (`**/*.test.tsx` everywhere, `**/migrations/*.sql`) | **Path rule** — a directory file cannot follow tests scattered across 40 folders |
| Applies everywhere | Project CLAUDE.md or an unscoped rule |

### Glob basics

| Pattern | Matches |
|---|---|
| `*.py` | `.py` files in the current directory level of the pattern |
| `**/*.py` | `.py` files at any depth |
| `src/api/**` | Everything under `src/api` |
| `**/migrations/*.sql` | SQL files in any `migrations` folder |

### Benefits

- Less irrelevant context → better attention to what matters.
- Each topic in its own small file → easier reviews and ownership (CODEOWNERS per rule file).

## Real-world example

**Monorepo with 30 services.** Test files live next to code in every service. The team first tried copying a test section into 30 directory CLAUDE.md files — they drifted apart within a month. Replacing them with one `.claude/rules/tests.md` scoped to `**/*_test.py` and `**/test_*.py` gave consistent behaviour and one place to update.

## Architecture

```
 .claude/rules/
   ├── tests.md        paths: ["**/test_*.py", "**/*_test.py"]   ← loads when editing any test
   ├── migrations.md   paths: ["**/migrations/*.sql"]            ← loads for migrations only
   └── security.md     (no paths)                                 ← always loaded
 Claude edits services/billing/test_invoice.py ─▶ loads tests.md + security.md, NOT migrations.md
```

## Python code

A helper to preview which rules would load for a given file — handy for reviewing rule globs in CI (uses `fnmatch`-style matching with `**` support via `pathlib`):

```python
import re, sys
from pathlib import Path, PurePosixPath

def rule_paths(rule: Path) -> list[str] | None:
    """Return the `paths:` globs from a rule's YAML frontmatter, or None if unscoped."""
    text = rule.read_text()
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m or "paths:" not in m.group(1):
        return None
    return re.findall(r'-\s*"?([^"\n]+)"?', m.group(1).split("paths:", 1)[1])

def rules_for(repo: Path, file: str) -> list[str]:
    loaded = []
    for rule in sorted((repo / ".claude" / "rules").glob("*.md")):
        globs = rule_paths(rule)
        if globs is None or any(PurePosixPath(file).full_match(g) for g in globs):   # Python 3.13+
            loaded.append(rule.name)
    return loaded

if __name__ == "__main__":
    print(rules_for(Path(sys.argv[1]), sys.argv[2]))
```

(`PurePosixPath.full_match` supports `**`; on Python < 3.13 use the `wcmatch` package. Claude Code's own matcher is authoritative — this is a review aid.)

## Hands-on exercise

In `labs/projects/claude_code_workflow/sample_app/.claude/rules/`:
1. Add `api.md` scoped to `app/api/**/*.py` requiring input validation with Pydantic models.
2. Add `migrations.md` scoped to `**/migrations/*.sql` requiring a `-- down:` section.
3. Run the helper for `app/api/orders.py` and `db/migrations/001_init.sql` and confirm the right rules load.

## Common mistakes

- Putting file-type conventions in many directory CLAUDE.md files (drift).
- Forgetting `**/` so the glob only matches at one level.
- Making every rule unscoped — no context savings.
- Writing rules so broad (`**/*`) they behave like global memory.

## Exam tips

- Conventions for files **scattered across directories** (tests, migrations, stories) → `.claude/rules/` with `paths` globs.
- Conventions for **one subtree** → directory CLAUDE.md is fine.
- The benefit asked about is usually "loads only when relevant → less context noise".

## Summary

Files in `.claude/rules/` can carry `paths:` globs in YAML frontmatter so they load only when Claude touches matching files. Use them for conventions organised by file type across the codebase; use directory CLAUDE.md for subtree-specific guidance; keep always-on rules few.

**Knowledge check:** Test files are spread across 40 directories. Where do the test conventions go? (A path-scoped rule like `paths: ["**/*.test.tsx"]`.)
