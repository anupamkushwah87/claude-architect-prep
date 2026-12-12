---
slug: claude-md-hierarchy
title: CLAUDE.md files — hierarchy, scoping and modular organisation
day: 8
domain: 3
objectives: ["3.1"]
subtopics: ["CLAUDE.md files", "Project-level instructions", "User-level instructions", "Directory-level files", "@imports and modular organisation", "Configuration hierarchy"]
minutes: 35
last_reviewed: 2026-12-12
docs: ["https://code.claude.com/docs/en/memory", "https://code.claude.com/docs/en/best-practices"]
---
## Simple explanation

CLAUDE.md files are **notes on the walls** that Claude reads before working:
- A note in **your own office** (`~/.claude/CLAUDE.md`) — your personal habits. Only you see it.
- A note at the **building entrance** (project `CLAUDE.md`) — rules for everyone working on this project. It travels with the repository.
- Notes on **specific room doors** (`frontend/CLAUDE.md`) — extra rules that matter when working in that part of the code.

If a teammate says "Claude never follows our test convention for me", the first question is: **which wall is that note on?**

## Learn

### Levels

| Level | Location | Loaded | Shared? |
|---|---|---|---|
| Managed policy | OS-level path set by IT | Always | Org-wide |
| User | `~/.claude/CLAUDE.md` | Always, every project | No |
| Project | `./CLAUDE.md` or `./.claude/CLAUDE.md` | When working in the repo | Yes (git) |
| Directory | `some/dir/CLAUDE.md` | When Claude works with files in that directory | Yes (git) |
| Rules | `.claude/rules/*.md` (optionally path-scoped) | Always, or when matching files are touched | Yes (git) |

More specific/project instructions are added on top of broader ones; when they conflict, the more specific instruction is generally followed.

### What belongs in project CLAUDE.md

- Build, test, lint commands (exact).
- Architecture overview and key directories.
- Coding conventions that apply broadly.
- Gotchas ("never edit generated files in `gen/`").
Keep it concise — everything in it consumes context in **every** session.

### Modular organisation

- **`@path` imports:** `@docs/testing.md` inside CLAUDE.md pulls that file in. Good for reusing existing docs.
- **`.claude/rules/`:** split by topic (`testing.md`, `api-conventions.md`, `deployment.md`) instead of one 600-line file. Rules can be path-scoped (next lesson).
- **Skills** for procedures needed only sometimes (they load on demand rather than always).

### Verifying what is loaded

`/memory` lists the memory files in effect and lets you open them. Use it whenever behaviour seems inconsistent between people.

## Real-world example

**Team-wide configuration problem.** A new developer's Claude Code ignores the team's rule "use `pytest -q --maxfail=1` and factory fixtures". Teammates' sessions follow it. `/memory` on the new machine shows no such rule. The rule lived in the tech lead's `~/.claude/CLAUDE.md` (user scope) for months. Fix: move it into `.claude/rules/testing.md` in the repo; commit; everyone (including CI runs) now gets it.

## Architecture

```
 ~/.claude/CLAUDE.md              (personal — not in git)
        +
 repo/CLAUDE.md                   (team: commands, architecture, @docs/architecture.md)
        +
 repo/.claude/rules/testing.md    (team topic file)
        +
 repo/services/payments/CLAUDE.md (loaded when working in payments/)
        ▼
 effective instructions for this session   ← check with /memory
```

## Python code

A small checker that a team can run in CI to keep memory files healthy (used in the Day 8 lab):

```python
import re, sys
from pathlib import Path

MAX_LINES = 200

def check_repo(root: Path) -> list[str]:
    problems = []
    main = next((p for p in (root / "CLAUDE.md", root / ".claude" / "CLAUDE.md") if p.exists()), None)
    if main is None:
        return ["No project CLAUDE.md (./CLAUDE.md or ./.claude/CLAUDE.md)"]
    text = main.read_text()
    if len(text.splitlines()) > MAX_LINES:
        problems.append(f"{main} has {len(text.splitlines())} lines; move topics into .claude/rules/")
    for ref in re.findall(r"(?m)(?:^|\s)@([\w./-]+\.md)", text):      # @imports must resolve
        if not (main.parent / ref).exists() and not (root / ref).exists():
            problems.append(f"Broken import @{ref}")
    if not re.search(r"(?i)\btest", text):
        problems.append("CLAUDE.md does not say how to run tests")
    gi = root / ".gitignore"
    if not gi.exists() or "settings.local.json" not in gi.read_text():
        problems.append(".claude/settings.local.json should be git-ignored")
    return problems

if __name__ == "__main__":
    issues = check_repo(Path(sys.argv[1] if len(sys.argv) > 1 else "."))
    print("\n".join(issues) or "CLAUDE.md layout OK")
    sys.exit(1 if issues else 0)
```

## Hands-on exercise

In `labs/daily/day08_claude_code_setup/`:
1. Write a project `CLAUDE.md` (≤ 60 lines) for the sample app: commands, architecture, three conventions, one `@docs/architecture.md` import.
2. Move testing conventions into `.claude/rules/testing.md`.
3. Write a personal preference that belongs in `~/.claude/CLAUDE.md` instead — and explain why it must not go in the repo.
4. Run `python check_config.py .`

## Common mistakes

- Team rules in user scope; personal preferences in project scope.
- One giant CLAUDE.md with procedures that are only occasionally needed (use skills / rules).
- Broken `@` imports after moving docs.
- Never checking `/memory` when behaviour differs between machines.

## Exam tips

- "Works for me but not for my teammate/CI" → instruction is in user-level config; move to project level.
- "CLAUDE.md is huge and hard to maintain" → split into `.claude/rules/` topic files or `@imports`.
- Directory-level CLAUDE.md applies to that subtree only.

## Summary

CLAUDE.md files form a hierarchy: managed policy, user (personal, not shared), project (shared via git) and directory-level files, plus modular `.claude/rules/` and `@imports`. Put team conventions in project scope, keep files concise, and use `/memory` to verify what is loaded.

**Knowledge check:** Why doesn't a rule in `~/.claude/CLAUDE.md` apply in CI? (User-level files are on one person's machine, not in the repository.)
