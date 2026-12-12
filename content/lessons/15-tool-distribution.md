---
slug: tool-distribution
title: Distributing tools across agents and configuring tool choice
day: 5
domain: 2
objectives: ["2.3"]
subtopics: ["Tool permissions and scoping", "How many tools per agent", "Constrained alternatives to generic tools", "tool_choice: auto, any, tool, none", "Designing reliable tools for production"]
minutes: 30
last_reviewed: 2026-12-12
docs: ["https://docs.claude.com/en/docs/agents-and-tools/tool-use/implement-tool-use", "https://docs.claude.com/en/docs/build-with-claude/structured-outputs"]
---
## Simple explanation

Give a new employee a toolbox with 4 tools they need and they will pick the right one quickly. Give them 18 tools, half of which belong to other departments, and they will hesitate, pick wrong tools, or "help" by doing jobs that are not theirs.

Agents are the same. Each agent should get **only the tools for its role**. And sometimes you want to *force* the employee to use a tool (for example, "you must fill in this form") — that is what **tool choice** settings are for.

## Learn

### Fewer, focused tools

> **Instructor summary of the exam concept:** giving an agent many tools (e.g. 18 instead of 4–5) degrades selection reliability; agents with tools outside their specialisation tend to misuse them (a synthesis agent starts doing web searches).

Guidelines:
- Scope tools to the agent's role (search agent: search tools; synthesis agent: no search tools).
- For frequent, simple cross-role needs, add a **narrow** tool rather than the full toolset — e.g. give the synthesis agent `verify_fact(claim, source_url)` instead of full web search; complex verifications still go back through the coordinator.
- Replace generic tools with **constrained** ones: `fetch_url(url)` (can fetch anything) → `load_document(doc_id)` that only accepts URLs from an approved domain list and validates them.

### tool_choice options

| Value | Meaning | Typical use |
|---|---|---|
| `{"type": "auto"}` (default) | Claude may call a tool or answer in text | Normal conversation |
| `{"type": "any"}` | Claude must call *some* tool | Guarantee structured output when several extraction schemas exist |
| `{"type": "tool", "name": "X"}` | Claude must call tool X | Force a specific step first, e.g. `extract_metadata` before enrichment |
| `{"type": "none"}` | Claude may not call tools | Final summarisation turn |

> **Version note (2026) — important:** forced choice (`any` / `tool`) returns a **400 error on Claude Opus 5.5, Sonnet 5.5 and Fable 5.1/5.2**. On those models use `auto` plus an explicit instruction naming the tool, `strict: true` tool schemas, or **structured outputs** (`output_config.format`) when the goal was JSON. Older models (e.g. Opus 5, Sonnet 5) still accept forced choice. The exam guide teaches the general concepts; know both the concept and this current restriction.

### Production-ready tool checklist

- Clear name and description with boundaries
- Strict schema; validation of meaning in code
- Structured errors with categories
- Idempotency for actions (a retried `create_ticket` must not create duplicates — accept an idempotency key)
- Least privilege (read-only where possible), audit logging
- Trimmed, normalised outputs
- Timeouts and local retries for transient failures

## Real-world example

**Multi-agent research system.** The synthesis agent had all 14 tools of the system "for flexibility". It started running fresh web searches mid-synthesis, producing unsourced claims and doubling cost. Re-scoping: search subagent (web_search, load_document), analysis subagent (load_document, extract_tables), synthesis subagent (only `verify_fact`, limited to already-collected sources). Cost dropped 35% and every claim in the report had a source.

## Architecture

```
 Before: every agent ─▶ [search, fetch_url, db_query, send_email, … 18 tools]   → misuse, confusion
 After:
   Search agent    ─▶ [web_search, load_document]
   Analysis agent  ─▶ [load_document, extract_tables]
   Synthesis agent ─▶ [verify_fact]   (narrow cross-role tool; complex checks → coordinator)
   Coordinator     ─▶ [Agent/Task tool to delegate]
```

## Python code

```python
import anthropic
from urllib.parse import urlparse

ALLOWED_DOMAINS = {"docs.internal.example.com", "ema.europa.eu"}

def load_document(url: str) -> dict:
    """Constrained replacement for a generic fetch_url tool."""
    host = urlparse(url).hostname or ""
    if urlparse(url).scheme != "https" or host not in ALLOWED_DOMAINS:
        return {"error_category": "permission", "retryable": False,
                "message": f"{host} is not an approved source. Allowed: {sorted(ALLOWED_DOMAINS)}"}
    return {"url": url, "text": fetch_and_clean(url)[:20000]}

SYNTHESIS_TOOLS = [{
    "name": "verify_fact",
    "description": "Check ONE claim against ONE already-collected source document. "
                   "Use only for quick confirmations. For new research, report the gap instead.",
    "input_schema": {"type": "object", "additionalProperties": False,
                     "properties": {"claim": {"type": "string"}, "source_id": {"type": "string"}},
                     "required": ["claim", "source_id"]},
    "strict": True,
}]

client = anthropic.Anthropic()
resp = client.messages.create(
    model="claude-opus-5-5", max_tokens=4000,
    tools=SYNTHESIS_TOOLS,
    tool_choice={"type": "auto"},          # forced choice would 400 on Opus 5.5 — steer via the prompt
    system="Before writing the summary, use verify_fact for any statistic you are not sure of.",
    messages=[{"role": "user", "content": "Synthesise these findings: ..."}],
)
```

## Hands-on exercise

Design the tool allocation for a 4-agent **insurance claims** system (intake, policy check, fraud screening, payout). List each agent's tools (max 5), one narrow cross-role tool, and which tool would need an idempotency key.

## Common mistakes

- "Give every agent every tool so it can handle anything."
- Generic tools (`run_sql`, `fetch_url`) without constraints.
- Using forced `tool_choice` on a model that rejects it, or assuming `auto` guarantees a tool call.
- Non-idempotent action tools combined with automatic retries → duplicate refunds/tickets.

## Exam tips

- Agent misusing out-of-role tools → **restrict its tools**; add a narrow tool for frequent needs.
- Need a guaranteed structured call when multiple schemas exist → `tool_choice: any` (concept), or on current models structured outputs / strict tools + instruction.
- Need a specific tool to run first → forced tool choice (concept), or a code-driven first step.

## Summary

Give each agent a small, role-specific toolset; add narrow cross-role tools only for frequent simple needs; replace generic tools with constrained ones. Know the four `tool_choice` modes and that current flagship models reject forced choice — use strict schemas, explicit instructions or structured outputs instead. Make action tools idempotent and auditable.

**Knowledge check:** The synthesis agent keeps doing web searches. What change addresses the root cause? (Remove search tools from it; give it a narrow verify tool and route new research through the coordinator.)
