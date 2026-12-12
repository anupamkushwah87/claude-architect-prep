---
slug: plan-mode
title: Plan mode vs direct execution
day: 10
domain: 3
objectives: ["3.4"]
subtopics: ["Plan mode", "When to plan vs execute directly", "Explore subagent for discovery", "Plan then execute"]
minutes: 25
last_reviewed: 2026-12-12
docs: ["https://code.claude.com/docs/en/common-workflows", "https://code.claude.com/docs/en/best-practices"]
---
## Simple explanation

Before renovating a house you draw a plan: which walls move, where the pipes go, in what order. You don't need a plan to change a light bulb.

**Plan mode** makes Claude Code act like the architect with the drawing board: it **reads and investigates but does not change files**, then proposes a plan you can review. **Direct execution** is just doing the job — perfect for small, clear tasks.

## Learn

### What plan mode does

In plan mode Claude can read, search and analyse, and must present a plan before making edits. You approve, adjust or reject the plan, then switch to execution. Enter it with Shift+Tab (cycling permission modes) or start with `claude --permission-mode plan`.

### When to use which

| Use **plan mode** when… | Use **direct execution** when… |
|---|---|
| Change spans many files / modules | Single-file, well-understood change |
| Several valid approaches exist (architecture decision) | The fix is clear (e.g. stack trace points to a null check) |
| Requirements are ambiguous | Requirements are precise |
| Risky: migrations, public APIs, security | Low risk, easy to revert |
| You need buy-in before work starts | Speed matters more than review |

Examples: restructuring a monolith into services, migrating a library used in 45 files, choosing a caching strategy → **plan**. Adding a date validation check, renaming a variable, fixing a typo-level bug → **direct**.

### Combining them

Plan first, then execute directly: the plan becomes the checklist for execution. For long tasks, save the plan to a file (e.g. `PLAN.md`) so it survives context compaction.

### Keeping discovery out of the main context

Investigation produces lots of output (file listings, search hits). Delegating it to the **Explore** subagent (or any read-only subagent) returns only a summary, keeping the main conversation focused for planning and execution.

## Real-world example

**Library migration.** A team must migrate from `requests` to `httpx` across 45 files, including retry logic and tests. Plan mode surfaces three approaches (adapter layer, big-bang replacement, gradual module-by-module) and identifies five files with custom session handling. The team picks the gradual approach; Claude then executes module by module in normal mode, running tests after each. A one-line bug in the same week — "`parse_date` crashes on empty string, stack trace attached" — is fixed directly in two minutes.

## Architecture

```
 Task ─▶ big / ambiguous / multi-file? ──yes──▶ PLAN MODE (read-only)
                    │                              │ Explore subagent for discovery (summary back)
                    no                             ▼
                    │                         proposed plan ─▶ human reviews/edits ─▶ PLAN.md
                    ▼                                                          │
             DIRECT EXECUTION ◀────────────────────────────────────────────────┘
             (edit → test → iterate)
```

## Python code

Running a plan-only pass programmatically with the Agent SDK, then executing after approval:

```python
import asyncio
from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query

async def run(prompt: str, mode: str, resume: str | None = None):
    opts = ClaudeAgentOptions(model="claude-opus-5-5", cwd="./service", permission_mode=mode,
                              resume=resume, setting_sources=["project"])
    session, text = None, ""
    async for m in query(prompt=prompt, options=opts):
        if isinstance(m, ResultMessage):
            session, text = m.session_id, m.result
    return session, text

async def main():
    sid, plan = await run("Plan the migration from requests to httpx. List files, risks and order. "
                          "Write the plan to PLAN.md format in your answer; do not edit code.", mode="plan")
    print(plan)
    if input("Approve plan? [y/N] ").lower() == "y":                      # human in the loop
        await run("Execute the approved plan step 1 only, then run tests.", mode="acceptEdits", resume=sid)

asyncio.run(main())
```

## Hands-on exercise

Classify each as plan or direct and justify: (1) add OAuth login to an app with existing session auth; (2) fix an off-by-one error shown in a failing test; (3) split `utils.py` (2,000 lines) into modules; (4) update a dependency's minor version; (5) design the caching layer for a new API.

## Common mistakes

- Using plan mode for trivial fixes (slow) or skipping it for architectural changes (rework).
- Letting discovery output flood the main context instead of delegating to a subagent.
- Losing the plan after compaction because it only existed in the conversation.

## Exam tips

- Keywords for plan mode: *architectural*, *multiple approaches*, *many files*, *ambiguous*, *risky*.
- Keywords for direct: *clear stack trace*, *single function*, *well-defined*.
- Explore/read-only subagents keep verbose discovery isolated.

## Summary

Plan mode explores read-only and proposes a plan for review; use it for large, ambiguous, multi-file or architectural work. Execute directly for small, precise changes. Combine them (plan, approve, execute), persist plans to files, and use subagents to keep discovery out of the main context.

**Knowledge check:** A clear stack trace points to one missing null check. Plan mode or direct? (Direct execution.)
