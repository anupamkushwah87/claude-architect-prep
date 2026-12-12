---
slug: skills-and-commands
title: Agent Skills and custom slash commands
day: 9
domain: 3
objectives: ["3.2"]
subtopics: ["Agent Skills", "Skill structure and configuration", "Custom commands and workflows", "Project vs personal scope", "context: fork and allowed-tools"]
minutes: 35
last_reviewed: 2026-12-12
docs: ["https://code.claude.com/docs/en/skills", "https://code.claude.com/docs/en/slash-commands", "https://docs.claude.com/en/docs/agents-and-tools/agent-skills/overview"]
---
## Simple explanation

A **skill** is a **recipe card** in a drawer. Claude does not read every recipe all day — it sees the **title and one-line description** of each card, and pulls out the full card only when the task needs it (or when you call it by name, like `/review`). A recipe card can also say "use only these utensils" (**allowed-tools**) and "cook this in a separate kitchen so the mess doesn't spread" (**context: fork**).

Compare with CLAUDE.md, which is the **poster on the wall** — always visible, so it should be short.

## Learn

### Where skills and commands live

| Scope | Location | Shared? |
|---|---|---|
| Project | `.claude/skills/<name>/SKILL.md` (and legacy `.claude/commands/<name>.md`) | ✅ via git |
| Personal | `~/.claude/skills/<name>/SKILL.md` (and `~/.claude/commands/`) | ❌ |
| Plugin | Bundled in an installed plugin | Per plugin |

Custom slash commands have been merged into skills in current Claude Code: a file in `.claude/commands/review.md` and a skill at `.claude/skills/review/SKILL.md` both create `/review`. Skills add a folder for supporting files and more frontmatter options.

### SKILL.md anatomy

```markdown
---
name: review-pr
description: Review the current branch's diff for bugs, security issues and missing tests. Use when the user asks for a code review or before opening a PR.
argument-hint: "[base-branch]"
allowed-tools: Read, Grep, Glob, Bash(git diff:*), Bash(pytest:*)
context: fork
---
Review the diff between the current branch and the base branch given in $ARGUMENTS (default: main).
1. Run `git diff <base>...HEAD`.
2. For each file report: line, issue, severity (critical/major/minor), suggested fix.
3. Skip style nits that ruff already enforces.
Return a summary table at the end.
```

| Field | Effect |
|---|---|
| `name` / `description` | How Claude (and you) find it; the description decides when Claude invokes it automatically |
| `argument-hint` | Shown in autocomplete so users pass the right arguments |
| `allowed-tools` | Tools the skill may use without asking while it runs — keeps it safe and focused |
| `context: fork` | Runs the skill in a **separate subagent context**; only the result returns, so verbose output doesn't pollute the main conversation |
| `$ARGUMENTS` | Text the user typed after the command |

> **Version note:** exact frontmatter keys evolve (e.g. `disable-model-invocation` prevents automatic use; `agent` selects a subagent type for forked skills). Check the docs for your version.

### Skills vs CLAUDE.md vs subagents

| Need | Use |
|---|---|
| Always-true conventions, build commands | CLAUDE.md / rules |
| A procedure used sometimes (release checklist, PR review) | Skill |
| A specialised worker with its own context/tools that Claude delegates to | Subagent (`.claude/agents/`) |

### Personal variants

Want a stricter version of the team's `/review`? Create `~/.claude/skills/review-strict/` with a **different name** — don't edit the shared one for personal taste.

## Real-world example

**Claude Code developer automation workflow.** A platform team ships three project skills: `/review-pr` (forked, read-only tools), `/release-notes` (reads `git log`, writes `CHANGELOG.md`), and `/new-endpoint` (scaffolds an API route with tests following team conventions). Onboarding time for new engineers to make a first correct endpoint fell from days to an hour because the procedure lives in the repo, versioned and reviewed like code.

## Architecture

```
 Session start: Claude sees skill NAMES + DESCRIPTIONS only (cheap)
 User: "/review-pr develop"  or  task matches description
        │
        ▼ load SKILL.md body
 context: fork ? ──yes──▶ subagent context (allowed-tools only) ──▶ returns summary ─┐
               └─no───▶ runs inline in main conversation                          ──┴▶ main thread
```

## Python code

Skills are Markdown, not Python — but teams often validate them in CI. This checker enforces house rules (used in Project 4):

```python
import re, sys
from pathlib import Path

REQUIRED = ("name", "description")

def frontmatter(path: Path) -> dict:
    m = re.match(r"^---\n(.*?)\n---\n", path.read_text(), re.S)
    if not m:
        return {}
    return {k.strip(): v.strip() for k, v in (line.split(":", 1) for line in m.group(1).splitlines() if ":" in line)}

def check_skills(root: Path) -> list[str]:
    problems = []
    for skill in (root / ".claude" / "skills").glob("*/SKILL.md"):
        fm = frontmatter(skill)
        for key in REQUIRED:
            if not fm.get(key):
                problems.append(f"{skill}: missing '{key}'")
        if len(fm.get("description", "")) < 40:
            problems.append(f"{skill}: description too short for reliable auto-invocation")
        if "Bash" in fm.get("allowed-tools", "") and "Bash(" not in fm.get("allowed-tools", ""):
            problems.append(f"{skill}: unrestricted Bash in allowed-tools; scope it, e.g. Bash(git diff:*)")
    return problems

if __name__ == "__main__":
    out = check_skills(Path(sys.argv[1] if len(sys.argv) > 1 else "."))
    print("\n".join(out) or "skills OK"); sys.exit(bool(out))
```

## Hands-on exercise

Day 9 lab (`labs/daily/day09_skills_hooks/`): write `.claude/skills/explain-module/SKILL.md` that explains a module for a newcomer, using only `Read, Grep, Glob`, with `context: fork` and an `argument-hint`. Then create a personal variant with a different name.

## Common mistakes

- Putting long procedures in CLAUDE.md (always loaded) instead of a skill (on demand).
- Vague descriptions → the skill is never auto-invoked or invoked at the wrong time.
- Unscoped `Bash` in `allowed-tools`.
- Personal tweaks made to the shared project skill.

## Exam tips

- Team-shared command → project `.claude/` (skills/commands); personal → `~/.claude/`.
- "Skill output floods the main conversation" → `context: fork`.
- "Limit what the skill can do" → `allowed-tools`.
- On-demand (skills) vs always-loaded (CLAUDE.md).

## Summary

Skills are on-demand, reusable procedures stored as `SKILL.md` with frontmatter (`name`, `description`, `argument-hint`, `allowed-tools`, `context: fork`). Project skills are shared through git; personal ones live in `~/.claude/`. Use forked context to isolate verbose work and scoped tools for safety.

**Knowledge check:** A `/analyze-logs` skill produces 3,000 lines of output that crowd the conversation. Which frontmatter fixes this? (`context: fork`.)
