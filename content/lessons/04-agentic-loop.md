---
slug: agentic-loop
title: The agentic loop — stop_reason, tool_use and end_turn
day: 2
domain: 1
objectives: ["1.1"]
subtopics: ["Agentic loop lifecycle", "stop_reason: tool_use versus end_turn", "Agent termination and completion conditions", "Loop anti-patterns"]
minutes: 40
last_reviewed: 2026-12-12
docs: ["https://docs.claude.com/en/docs/agents-and-tools/tool-use/overview", "https://docs.claude.com/en/docs/agents-and-tools/tool-use/implement-tool-use"]
---
## Simple explanation

Imagine Claude is a manager who needs information from three employees. Claude asks an employee for information, waits for the response, reviews it and decides what to do next. This continues until the manager has completed the task.

In an AI application, this is called an **agentic loop**. The "asking" is a `tool_use` block, the "waiting" is your code running the tool, the "response" is a `tool_result`, and "completed" is `stop_reason == "end_turn"`.

## Learn

### Why a loop is needed

One response can only *request* tools; it cannot see their results. To use a result, Claude needs another turn. Some tasks need five or ten rounds. The loop automates "run tools → send results → ask again".

### The loop in five steps

1. Call the API with `messages` and `tools`.
2. If `stop_reason == "tool_use"`: append the assistant content (with its `tool_use` blocks) to `messages`.
3. Execute **each** `tool_use` block; build one `tool_result` per call with the matching `tool_use_id`.
4. Append **one user message** containing **all** the tool results. Go to 1.
5. If `stop_reason == "end_turn"`: the task is done — return the final text.

### The correct termination condition

The loop ends because **Claude says it is done** (`end_turn`), not because of something your code guesses.

| Termination approach | Verdict | Why |
|---|---|---|
| `stop_reason == "end_turn"` | ✅ Correct primary condition | Structured signal from the API |
| Search the reply text for "done", "complete", "final answer" | ❌ Anti-pattern | Natural language is ambiguous; the model may say "done checking the first order" mid-task |
| Stop after N iterations as the main rule | ❌ Anti-pattern as *primary* condition | Cuts off legitimate long tasks; a cap is fine only as a **safety net** that raises an alert |
| Stop when the response contains any text block | ❌ Anti-pattern | Claude often writes text *and* a tool_use in the same response ("Let me check that order…") |

Also handle the other stop reasons: `max_tokens` (truncated — not done), `pause_turn` (resend to continue a server-tool turn), `refusal` (stop and handle).

> **Official:** The documented manual loop continues while Claude requests tools and stops on `end_turn`; tool results are returned in a user message as `tool_result` blocks whose `tool_use_id` matches the request.

### Model-driven vs pre-configured decisions

In an agent, **Claude** chooses the next tool based on results so far. In a decision tree, **your code** chooses. Agents trade predictability for flexibility; Domain 1.4 shows how to add hard guarantees where needed.

## Real-world example

**Customer support resolution agent** — "I was charged twice for order 5521."

1. Claude → `tool_use get_customer(email=…)` → result: customer C-88, verified.
2. Claude → `tool_use lookup_order(order_id="5521")` → result: two payments of $49.
3. Claude → `tool_use process_refund(order_id="5521", amount=49)` → result: refund R-301 created.
4. Claude → text: "I've refunded the duplicate $49 charge (ref R-301)…" with `stop_reason = end_turn`.

Four API calls, three tool executions, one loop. Notice step 2's result *changed* what Claude did next — that is model-driven control.

## Architecture

```
          ┌─────────────────────────────────────────────────────────┐
          │                    YOUR LOOP (code)                      │
 user ──▶ │ messages ──▶ messages.create(tools=…) ──▶ response        │
          │                     ▲                       │            │
          │                     │            stop_reason?            │
          │                     │        ┌──────────┴───────────┐    │
          │  append user msg with ALL    │ "tool_use"           │ "end_turn"
          │  tool_result blocks          ▼                      ▼    │
          │                     execute each tool_use      return final text
          │                     (your functions)                     │
          └─────────────────────────────────────────────────────────┘
```

## Python code

```python
import json
import anthropic

client = anthropic.Anthropic()
TOOLS = [{
    "name": "lookup_order",
    "description": "Get status, items and payments for ONE order by its numeric order ID (e.g. '5521'). "
                   "Use when the customer mentions an order number. Do not use for customer lookups.",
    "input_schema": {"type": "object",
                     "properties": {"order_id": {"type": "string", "description": "Digits only"}},
                     "required": ["order_id"]},
}]

def lookup_order(order_id: str) -> dict:                          # your real system call
    return {"order_id": order_id, "status": "delivered", "payments": [49.0, 49.0]}

def run_tool(name: str, args: dict) -> str:
    if name == "lookup_order":
        return json.dumps(lookup_order(**args))
    raise ValueError(f"unknown tool {name}")

def run_agent(user_text: str, max_iterations: int = 25) -> str:
    messages = [{"role": "user", "content": user_text}]
    for _ in range(max_iterations):                                # SAFETY NET only
        resp = client.messages.create(model="claude-opus-5-5", max_tokens=4000,
                                      tools=TOOLS, messages=messages)
        if resp.stop_reason == "end_turn":                         # PRIMARY stop condition
            return "".join(b.text for b in resp.content if b.type == "text")
        if resp.stop_reason == "pause_turn":                       # server tool paused: resend
            messages.append({"role": "assistant", "content": resp.content})
            continue
        if resp.stop_reason != "tool_use":                         # max_tokens / refusal etc.
            raise RuntimeError(f"Stopped unexpectedly: {resp.stop_reason}")
        messages.append({"role": "assistant", "content": resp.content})   # keep tool_use blocks
        results = []
        for block in resp.content:
            if block.type == "tool_use":
                try:
                    out, err = run_tool(block.name, block.input), False
                except Exception as e:                              # report errors, don't crash
                    out, err = f"Error: {e}", True
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": out, "is_error": err})
        messages.append({"role": "user", "content": results})     # ALL results in ONE message
    raise RuntimeError("Iteration safety cap reached — alert a human")

print(run_agent("I was charged twice for order 5521."))
```

Line notes: the `for … range(max_iterations)` is a **guard**, not the stop rule; `end_turn` returns; unknown stop reasons raise instead of silently looping; each `tool_result` echoes `block.id`; errors become `is_error: True` results so Claude can react.

## Hands-on exercise

Open `labs/daily/day02_agent_loop.py`:
1. Run it with `--offline` and trace each iteration in the printed log.
2. Replace the `end_turn` check with "stop if the text contains 'done'". Run the offline script — it includes a reply that says "done with step one" while still calling a tool. Watch the bug.
3. Restore the correct check and add handling for `max_tokens` that logs and raises.

## Common mistakes

- Sending each tool result in a **separate** user message — parallel calls must be answered together in one message.
- Forgetting to append the assistant message before the tool results → the API rejects results whose `tool_use_id` it cannot find.
- Treating the iteration cap as the success condition.
- Swallowing tool exceptions so Claude never learns the call failed.

## Exam tips

- Any option that decides completion by **parsing natural-language text** is wrong.
- "Arbitrary iteration cap as the primary stopping mechanism" is a named anti-pattern.
- If a response contains both text and `tool_use`, the loop must continue.
- Remember: tool results go back in a **user** role message.

## Summary

The agentic loop calls Claude, runs any requested tools, returns all results in one user message with matching IDs, and repeats until `stop_reason == "end_turn"`. Use an iteration cap only as a safety net; handle `max_tokens`, `pause_turn` and `refusal` explicitly; never infer completion from the wording of the reply.

**Knowledge check:** Claude replies "Let me look that up" plus a `tool_use` block. Should the loop end? (No — `stop_reason` is `tool_use`.)
