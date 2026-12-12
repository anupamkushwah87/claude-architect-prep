---
slug: sessions-retries-hitl
title: Sessions, retries, human-in-the-loop and termination
day: 4
domain: 1
objectives: ["1.7", "5.2"]
subtopics: ["Session state, resumption and forking", "Error handling and retries", "Human-in-the-loop workflows", "Agent termination and completion conditions"]
minutes: 35
last_reviewed: 2026-12-12
docs: ["https://docs.claude.com/en/api/agent-sdk/sessions", "https://code.claude.com/docs/en/cli-reference", "https://docs.claude.com/en/api/errors"]
---
## Simple explanation

Think of an agent session as a **saved video game**. You can:
- **Resume** — load the save and continue where you stopped.
- **Fork** — copy the save so you can try a risky path without losing the original.
- **Start a new game with notes** — if the world has changed a lot since you saved (files edited, data updated), loading the old save would confuse you, so you start fresh and bring a short summary of what you learned.

**Retries** are like redialling a busy phone line: worth it if the line was busy (temporary), pointless if the number does not exist (permanent).

**Human-in-the-loop** means the agent pauses for a person at important moments — approving a payment, answering a question it cannot resolve.

## Learn

### Resume, fork or start fresh?

| Situation | Choice |
|---|---|
| Continue yesterday's investigation; nothing important changed | Resume (`claude --resume <name-or-id>`, SDK `resume=session_id`) |
| Compare two approaches from the same analysis | Fork (`fork_session=True` when resuming) |
| Code/data changed significantly since the session; old tool results are stale | New session + structured summary of findings |
| Resuming after you edited 3 files | Resume **and tell the agent exactly which files changed** so it re-reads them |

Stale tool results are dangerous: the model trusts what it "saw" earlier.

### Retries

| Error type | Examples | Retry? |
|---|---|---|
| Transient | Timeout, 429 rate limit, 529 overloaded, connection reset | Yes — with exponential backoff (the Anthropic SDK already retries these; default `max_retries=2`) |
| Validation | Missing field, bad date format | Fix the input first (often the model can, given a clear error) |
| Business rule | Refund window expired | No — explain to the user or escalate |
| Permission | Not allowed to access record | No — escalate or report |

Retries belong **close to the failure**: a subagent should retry a timed-out search itself, and only report upward if it still fails.

### Human-in-the-loop (HITL) patterns

- **Approval gates:** risky actions pause for confirmation (Agent SDK `permission_mode`, `can_use_tool` callback, or a PreToolUse hook returning `ask`).
- **Escalation:** the agent hands off with a structured summary.
- **Clarification:** the agent asks the user a question instead of guessing (e.g. several matching customers).

### Termination conditions

Normal: `end_turn`. Safety nets: max turns (`max_turns` in the SDK), budget limits (`max_budget_usd`), wall-clock timeouts — each should **alert** rather than silently pretend success.

## Real-world example

**Enterprise data analysis assistant.** An analyst runs a 2-hour session exploring churn drivers, names it `churn-q3`, and stops for the day. Overnight the data team fixes a bug in the `customers` table. Next morning:
- Resuming blindly → the agent repeats conclusions based on the buggy data.
- Correct: start a new session with a summary ("Hypotheses tested: A, B; tentative findings…; NOTE: customers table was corrected on 2026-12-11, re-query before relying on churn counts").
Later the analyst forks the session to try two segmentation strategies side by side.

## Architecture

```
 session S1 ──────●───────●──────── (resume S1: same context continues)
                  │
                  └── fork ─▶ S1-a  (alternative approach, independent from here)
 stale world? ─▶ new session S2  +  summary(S1)  +  "files changed: a.py, b.py"

 Errors:  transient ─▶ retry w/ backoff (local) ─▶ still failing ─▶ structured error upward
          validation ─▶ fix input ─▶ retry once
          business/permission ─▶ no retry ─▶ explain / escalate (human-in-the-loop)
```

## Python code

```python
import anthropic, random, time

client = anthropic.Anthropic(max_retries=3)          # SDK retries 429/5xx/timeouts with backoff

def call_with_app_level_retry(fn, attempts=3):
    """Application-level retry for YOUR tools (the SDK only covers API calls)."""
    for i in range(attempts):
        try:
            return fn()
        except TimeoutError:                           # transient -> retry
            time.sleep((2 ** i) + random.random())     # exponential backoff + jitter
        except PermissionError as e:                   # permanent -> do not retry
            return {"error": "permission", "retryable": False, "detail": str(e)}
    return {"error": "timeout", "retryable": True, "detail": f"failed after {attempts} attempts"}
```

Agent SDK sessions (signatures from `claude-agent-sdk` 0.2.x):

```python
from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query

async def run(prompt, resume=None, fork=False):
    opts = ClaudeAgentOptions(model="claude-opus-5-5", resume=resume, fork_session=fork,
                              max_turns=40, permission_mode="default")
    async for m in query(prompt=prompt, options=opts):
        if isinstance(m, ResultMessage):
            return m.session_id                       # store it to resume later

# sid = await run("Investigate churn drivers")
# await run("Note: I edited src/metrics.py since last time; re-read it. Continue.", resume=sid)
# alt = await run("Try segmenting by contract type instead.", resume=sid, fork=True)
```

## Hands-on exercise

1. In `labs/daily/day04_hooks_and_gates.py`, make the `search_kb` tool time out twice then succeed; confirm the local retry hides the transient error from the model.
2. Make it fail with a permission error and confirm the model receives a structured, non-retryable error and escalates.
3. Write the summary you would pass to a new session after a code base changed under an old session.

## Common mistakes

- Retrying permanent errors (wastes money and time, may hit rate limits).
- Wrapping the SDK in another retry loop that multiplies retries.
- Resuming sessions whose tool results are stale without telling the agent what changed.
- Using an iteration cap as the "success" signal.

## Exam tips

- "Prior tool results are outdated" → start fresh with a summary (or resume and explicitly list changed files).
- "Explore two alternatives from the same baseline" → fork.
- Retries are for transient failures; business-rule and permission errors need explanation or escalation.

## Summary

Resume sessions when context is still valid, fork to explore alternatives, and start fresh with a summary when the world has changed. Retry only transient errors, close to where they happen, with backoff. Put humans in the loop for approvals, escalations and clarifications, and treat safety caps as alerts, not success.

**Knowledge check:** A tool returns "refund window expired". Retry? (No — business-rule error; explain or escalate.)
