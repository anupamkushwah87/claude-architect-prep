---
slug: tool-results-and-history
title: Executing tools, returning results and managing history
day: 2
domain: 1
objectives: ["1.1", "5.1"]
subtopics: ["Tool execution and returning tool results", "Parallel tool calls", "Conversation history management", "Trimming verbose tool output"]
minutes: 35
last_reviewed: 2026-12-12
docs: ["https://docs.claude.com/en/docs/agents-and-tools/tool-use/implement-tool-use", "https://docs.claude.com/en/docs/build-with-claude/context-windows"]
---
## Simple explanation

When Claude asks for a tool, it hands you a **numbered request slip** (`tool_use` with an `id`). When you come back with the answer you must staple the **same number** to it (`tool_use_id`) so Claude knows which answer belongs to which question. If Claude hands you three slips at once, you bring back **all three answers in one envelope**.

Everything you send back becomes part of the conversation history. If you dump a 300-line database record into the envelope every time, the conversation fills up fast and the important bits get buried. So you return **what is useful**, not everything.

## Learn

### Why the ID matching matters

Claude can request several tools in one turn (parallel tool use). The API pairs each `tool_result` with its request using `tool_use_id`. Missing or mismatched IDs → the request is rejected.

### Rules for returning results

| Rule | Reason |
|---|---|
| Append the assistant turn (with `tool_use` blocks) **before** the results | The results reference IDs in that turn |
| Put **all** results for one turn in **one** user message | Splitting them trains the model away from parallel calls and can break pairing |
| One `tool_result` per `tool_use` — including failures | A missing result leaves the request unanswered |
| Use `is_error: true` for failures, with a helpful message | Claude can retry, choose another tool or explain |
| Return concise, relevant fields | Saves context; reduces "lost in the middle" errors |

> **Official:** Return a `tool_result` for each `tool_use`; failed tools should return `is_error: true` rather than being dropped.

### History management basics

History grows by one assistant turn plus one tool-result turn per loop iteration. Long agent runs can reach tens of thousands of tokens. Strategies (expanded on Day 13):

- **Trim at the source:** the tool returns only fields the agent needs (status, amount, date — not 40 internal columns).
- **Keep a facts block:** exact amounts, IDs and dates the agent must not lose.
- **Summarise or compact** older turns when approaching limits — but never summarise away critical numbers.

## Real-world example

**Order lookup returns 40 fields** (warehouse codes, internal flags, audit timestamps). A support agent only needs `status`, `items`, `total`, `payment_status`, `delivered_at`. Over a 12-step conversation the untrimmed version adds ~15,000 tokens of noise; the agent starts quoting an internal "hold_flag" field to the customer. Trimming in the tool wrapper fixes both cost and accuracy — and the fix is in **code**, not in the prompt.

## Architecture

```
 assistant turn (one response)                 user turn (your reply)
 ┌───────────────────────────────┐             ┌──────────────────────────────────────┐
 │ text: "Checking both orders"  │             │ tool_result tool_use_id=toolu_A  ✔    │
 │ tool_use id=toolu_A lookup 11 │ ──execute──▶│ tool_result tool_use_id=toolu_B  ✖    │
 │ tool_use id=toolu_B lookup 12 │  (parallel) │   is_error=true "Order 12 not found"  │
 └───────────────────────────────┘             └──────────────────────────────────────┘
          ▲ appended to history first                     ▲ ONE message, ALL results
```

## Python code

```python
import json
from concurrent.futures import ThreadPoolExecutor

KEEP = ("order_id", "status", "items", "total", "payment_status", "delivered_at")

def lookup_order_trimmed(order_id: str) -> dict:
    raw = backend_lookup(order_id)                      # 40+ fields from the real system
    return {k: raw[k] for k in KEEP if k in raw}        # return only what the agent needs

def execute(block) -> dict:
    """Run one tool_use block and ALWAYS return a tool_result dict."""
    try:
        result = TOOL_FUNCS[block.name](**block.input)
        return {"type": "tool_result", "tool_use_id": block.id, "content": json.dumps(result)}
    except KeyError:
        return {"type": "tool_result", "tool_use_id": block.id, "is_error": True,
                "content": f"Unknown tool {block.name}"}
    except Exception as e:
        return {"type": "tool_result", "tool_use_id": block.id, "is_error": True,
                "content": f"{type(e).__name__}: {e}"}

def handle_tool_turn(resp, messages):
    messages.append({"role": "assistant", "content": resp.content})          # 1. assistant first
    calls = [b for b in resp.content if b.type == "tool_use"]
    with ThreadPoolExecutor() as pool:                                         # 2. run in parallel
        results = list(pool.map(execute, calls))
    messages.append({"role": "user", "content": results})                    # 3. one message, all results
```

`execute` never raises: every call yields a result, errors are flagged with `is_error`. `lookup_order_trimmed` is where context discipline starts.

## Hands-on exercise

In `labs/daily/day02_agent_loop.py` (offline mode the scripted model asks for two orders at once):
1. Change the code to send each result in its own user message. Read the error/behaviour.
2. Make one tool raise an exception and confirm the agent receives `is_error: true` and explains the problem instead of crashing.
3. Add a trimming wrapper and print the token estimate (`len(json.dumps(result))/4`) before and after.

## Common mistakes

- Dropping failed tool calls instead of returning an error result.
- Returning raw API payloads with dozens of irrelevant fields.
- Re-ordering or editing earlier history turns (breaks pairing and can invalidate cached prefixes).
- Converting `response.content` to a string before appending — tool_use blocks are lost.

## Exam tips

- "Multiple tool calls in one response" → execute all, return all results together, IDs matching.
- Questions about agents "quoting irrelevant data" or "running out of context during long investigations" often have the answer **trim tool output to relevant fields** or **keep a structured facts block**.
- `is_error` exists so the model can recover; silent suppression is an anti-pattern.

## Summary

Each `tool_use` gets exactly one `tool_result` with the same ID; all results from a turn go back in a single user message after the assistant turn is appended. Failures are returned with `is_error`. Keep history useful by trimming tool output to relevant fields from the start.

**Knowledge check:** Claude requested three tools; one failed. How many `tool_result` blocks do you send? (Three — one flagged `is_error: true`.)
