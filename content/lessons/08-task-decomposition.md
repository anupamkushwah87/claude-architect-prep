---
slug: task-decomposition
title: Task decomposition strategies — chaining vs adaptive plans
day: 3
domain: 1
objectives: ["1.6"]
subtopics: ["Prompt chaining", "Dynamic adaptive decomposition", "Per-file passes and integration passes", "Attention dilution"]
minutes: 30
last_reviewed: 2026-12-12
docs: ["https://www.anthropic.com/engineering/building-effective-agents", "https://docs.claude.com/en/docs/build-with-claude/prompt-engineering/chain-prompts"]
---
## Simple explanation

Two ways to tackle a big job:

- **Recipe (prompt chaining):** the steps are known in advance. Chop, then fry, then plate. You can write them down before you start.
- **Detective work (adaptive decomposition):** you don't know the steps until you see the clues. You look around, form a plan, and change it as you learn.

Use the recipe when the work is predictable; use detective-style planning when it is open-ended.

## Learn

### Prompt chaining

A fixed sequence of calls where each step's output feeds the next. Each call has a narrow focus, which improves quality and makes failures easy to locate.

Example — reviewing a 14-file pull request:
1. **Per-file pass:** review each file on its own for local issues (one call per file).
2. **Integration pass:** one call that receives the per-file summaries and looks for cross-file problems (API contract mismatches, data flow).

Why not one big call? **Attention dilution:** with 14 files in one prompt the model gives detailed feedback on some files, superficial feedback on others, misses obvious bugs and may contradict itself (flagging a pattern in one file, approving the same pattern in another).

### Adaptive (dynamic) decomposition

For open-ended work — "add comprehensive tests to this legacy codebase" — you cannot list the steps up front. A good pattern:
1. **Map the structure** (what modules exist, what is already tested).
2. **Identify high-impact areas** (complex, critical, untested).
3. **Create a prioritised plan** — and revise it as dependencies are discovered.

### Choosing

| Signal | Strategy |
|---|---|
| Same steps every time; multi-aspect review | Prompt chaining |
| Unknown terrain; discoveries change the plan | Adaptive decomposition |
| Large input that exceeds focused attention | Split into chunks + integration pass |
| Steps independent | Run chunks in parallel |

> **Instructor note:** "Use a bigger context window" or "use a more capable model" does not fix attention dilution — focused passes do.

## Real-world example

**Enterprise data analysis assistant** producing a monthly KPI pack:
- Chained: (1) pull metrics → (2) validate against thresholds → (3) write commentary → (4) format slides. Predictable; each step can be tested.

**Software development agent** asked to "find why checkout latency doubled":
- Adaptive: profile endpoints → discover a new ORM query → inspect the migration → discover a missing index → plan changes. The path depended on each finding.

## Architecture

```
 Prompt chaining (fixed)                    Adaptive decomposition
 file1 ─▶ review ─┐                          ┌─▶ map structure ─▶ prioritise ─▶ plan v1
 file2 ─▶ review ─┼─▶ integration pass ─▶ report   │                               │
 fileN ─▶ review ─┘   (cross-file issues)    │     ◀── new discovery ──── execute ◀─┘
 (per-file passes can run in parallel)      └─────── revise plan v2 …
```

## Python code

```python
import anthropic
from concurrent.futures import ThreadPoolExecutor

client = anthropic.Anthropic()
MODEL = "claude-opus-5-5"

def ask(system: str, content: str) -> str:
    r = client.messages.create(model=MODEL, max_tokens=4000, system=system,
                               messages=[{"role": "user", "content": content}])
    return "".join(b.text for b in r.content if b.type == "text")

def review_file(path: str, diff: str) -> str:                       # pass 1: local, focused
    return ask("Review ONE file's diff for bugs, security and error handling. "
               "Report: line, issue, severity (critical/major/minor), fix. Skip style nits.",
               f"File: {path}\n```diff\n{diff}\n```")

def integration_pass(summaries: dict[str, str]) -> str:              # pass 2: cross-file
    joined = "\n\n".join(f"## {p}\n{s}" for p, s in summaries.items())
    return ask("You check cross-file consistency: API contracts, renamed functions, data flow, "
               "duplicated logic. Use the per-file findings below; report only cross-file issues.", joined)

def review_pr(diffs: dict[str, str]) -> str:
    with ThreadPoolExecutor(max_workers=8) as pool:                  # per-file passes in parallel
        summaries = dict(zip(diffs, pool.map(lambda p: review_file(p, diffs[p]), diffs)))
    return integration_pass(summaries)
```

## Hands-on exercise

1. Pick a multi-file change from any repository you know (or the sample app in `labs/projects/claude_code_workflow`).
2. Write the per-file prompt and the integration prompt.
3. Write a 5-step adaptive plan for "add tests to the untested `billing` module", including where the plan might change.

## Common mistakes

- Reviewing a large PR in one pass and blaming the model for inconsistency.
- Forcing a rigid chain on exploratory work, so the agent cannot react to discoveries.
- Skipping the integration pass — per-file reviews miss cross-file bugs.

## Exam tips

- Inconsistent depth across many files → split into per-file passes + an integration pass.
- Open-ended task with unknown scope → map first, then prioritise, then adapt.
- Answers that only enlarge the context window or switch models usually miss the point.

## Summary

Use prompt chaining for predictable, multi-aspect tasks (focused per-item passes plus an integration pass) and adaptive decomposition for open-ended investigations (map, prioritise, revise). Focused passes fix attention dilution better than larger contexts.

**Knowledge check:** A 14-file review gives detailed feedback on 4 files and shallow feedback on 10. Best fix? (Per-file passes plus a cross-file integration pass.)
