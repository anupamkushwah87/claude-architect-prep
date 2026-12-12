---
slug: agent-sdk-hooks
title: Agent SDK architecture and lifecycle hooks
day: 4
domain: 1
objectives: ["1.5"]
subtopics: ["Agent SDK architecture", "Lifecycle hooks", "PreToolUse policy enforcement", "PostToolUse data normalisation"]
minutes: 40
last_reviewed: 2026-12-12
docs: ["https://docs.claude.com/en/api/agent-sdk/overview", "https://docs.claude.com/en/api/agent-sdk/hooks", "https://code.claude.com/docs/en/hooks"]
---
## Simple explanation

A **hook** is a checkpoint guard your code places on the agent's path. Before a tool runs, a **PreToolUse** guard can say "stop — that refund is too big, send it to a manager instead". After a tool runs, a **PostToolUse** guard can tidy the result — for example turning `1735689600` into `2025-01-01T00:00:00Z` — before Claude reads it.

The key word is **guarantee**. A prompt saying "never refund more than $500" is a strong suggestion that works most of the time. A hook that blocks refunds over $500 works **every** time, because it is ordinary code.

## Learn

### The Claude Agent SDK in one paragraph

The **Claude Agent SDK** (`claude-agent-sdk` for Python) packages the Claude Code agent harness as a library: the agentic loop, built-in tools (Read, Write, Edit, Bash, Grep, Glob, web tools), MCP connections, subagents, permissions, sessions and **hooks**. You call `query(prompt, options)` or use `ClaudeSDKClient`; it drives the loop for you. (It is a different product from the Messages API *Tool Runner*, which only loops over tools you define.)

### Hook events you should know

| Event | Fires | Typical use |
|---|---|---|
| `PreToolUse` | Before a tool executes | Block / allow / ask; rewrite input; enforce policy |
| `PostToolUse` | After a tool succeeds | Normalise or redact output; add context; audit log |
| `UserPromptSubmit` | When a prompt is submitted | Add context, block disallowed requests |
| `Stop` / `SubagentStop` | When the agent/subagent finishes | Final checks, notifications |
| `PreCompact` | Before context compaction | Save important state |
| `SessionStart` | Session begins/resumes | Load context |

Hooks use a **matcher** (tool name or pattern) so they run only for relevant tools.

### Why hooks beat prompts for hard rules

| Approach | Compliance | Good for |
|---|---|---|
| System-prompt instruction | Probabilistic (high but < 100%) | Style, preferences, soft guidance |
| Hook / programmatic gate | Deterministic | Financial limits, identity checks, data redaction, compliance |

> **Official (SDK types):** a PreToolUse hook can return `permissionDecision` (`allow`/`deny`/`ask`), `permissionDecisionReason` and `updatedInput`; a PostToolUse hook can return `additionalContext` and `updatedToolOutput` / `updatedMCPToolOutput`.

### Data normalisation with PostToolUse

Different backends return dates as Unix epochs, ISO strings or "12/01/2025"; statuses as `3` or `"SHIPPED"`. Normalising in one hook means Claude always sees one consistent format, which reduces reasoning errors and keeps prompts simpler.

## Real-world example

**Insurance claims processing agent.** Policy: payouts above $5,000 require an adjuster. The team first added "Never approve payouts above $5,000" to the prompt; an audit found 3 of 2,000 large claims approved automatically. They added a PreToolUse hook on `approve_payout`: if `amount > 5000`, deny with reason "Requires adjuster — call escalate_to_adjuster". The model reads the reason and escalates. Audit failures: zero. A PostToolUse hook on `get_claim` converts three date formats from legacy systems into ISO 8601, fixing a bug where the agent misjudged claim deadlines.

## Architecture

```
 Claude ──tool_use approve_payout(amount=7200)──▶ PreToolUse hook (matcher: approve_payout)
                                                   │ amount > 5000?
                                         yes ◀─────┴─────▶ no
                         deny + reason "escalate"          execute tool
                                   │                            │
                                   ▼                            ▼
                   Claude reads reason → calls        PostToolUse hook (matcher: get_*)
                   escalate_to_adjuster               normalise dates/status → Claude
```

## Python code

```python
import asyncio
from datetime import datetime, timezone
from claude_agent_sdk import ClaudeAgentOptions, HookMatcher, query

REFUND_LIMIT = 500

async def refund_limit(input_data, tool_use_id, context):
    """PreToolUse: deterministic policy. Runs BEFORE the refund tool."""
    amount = float(input_data["tool_input"].get("amount", 0))
    if amount > REFUND_LIMIT:
        return {"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": f"Refunds over ${REFUND_LIMIT} need a human. "
                                        "Call escalate_to_human with a summary instead."}}
    return {}                                            # no opinion -> normal permission flow

async def normalise_dates(input_data, tool_use_id, context):
    """PostToolUse: give Claude ISO-8601 dates no matter which backend answered."""
    out = input_data["tool_response"]
    if isinstance(out, dict) and isinstance(out.get("created"), int):
        out = {**out, "created": datetime.fromtimestamp(out["created"], tz=timezone.utc).isoformat()}
        return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "updatedToolOutput": out}}
    return {}

options = ClaudeAgentOptions(
    model="claude-opus-5-5",
    hooks={
        "PreToolUse": [HookMatcher(matcher="mcp__billing__process_refund", hooks=[refund_limit])],
        "PostToolUse": [HookMatcher(matcher="mcp__billing__get_order", hooks=[normalise_dates])],
    },
)

async def main():
    async for msg in query(prompt="Refund order 991 in full ($740).", options=options):
        print(type(msg).__name__)

asyncio.run(main())
```

The same idea works in a hand-written Messages API loop: call your own `pre_tool(name, input)` before executing and `post_tool(name, output)` after (see `labs/daily/day04_hooks_and_gates.py`, which runs offline).

## Hands-on exercise

In `labs/daily/day04_hooks_and_gates.py`:
1. Run `--offline`; the scripted model attempts a $740 refund. Confirm the pre-hook blocks it and the model escalates.
2. Add a PostToolUse normaliser that maps numeric status codes `{1: "pending", 2: "shipped", 3: "delivered"}`.
3. Add a redaction hook that masks card numbers in tool output before Claude sees them.

## Common mistakes

- Relying on prompt wording ("NEVER…", "CRITICAL") for rules with financial or legal consequences.
- Blocking silently — always give a reason so the model can choose the right next action.
- Normalising data in the prompt ("note that dates may be epochs…") instead of in code.
- Writing hooks that match every tool and slow everything down.

## Exam tips

- "Must always", "compliance", "financial threshold", "audit found violations despite the prompt" → **hook or programmatic gate**.
- Inconsistent formats from multiple tools → **PostToolUse normalisation**.
- Prompt-only answers and "use a more capable model" answers are typical distractors for hard rules.

## Summary

The Agent SDK provides the agent loop, built-in tools, subagents and hooks. PreToolUse hooks enforce policy before execution (deny with a reason, ask, or rewrite input); PostToolUse hooks transform results before the model sees them. Use hooks wherever a rule must hold 100% of the time.

**Knowledge check:** The prompt forbids refunds above $500 but audits show occasional violations. What is the robust fix? (A PreToolUse hook that blocks and redirects to escalation.)
