---
slug: tool-errors
title: Input validation and structured tool error responses
day: 5
domain: 2
objectives: ["2.2"]
subtopics: ["Input validation", "Error responses", "Tool execution lifecycle", "isError / is_error", "Error categories and retryability"]
minutes: 35
last_reviewed: 2026-12-12
docs: ["https://docs.claude.com/en/docs/agents-and-tools/tool-use/implement-tool-use", "https://modelcontextprotocol.io/specification/2025-06-18/server/tools"]
---
## Simple explanation

When a vending machine fails, there's a big difference between a display that says **"ERROR"** and one that says **"Out of cola — try lemonade"** or **"Exact change only — insert coins"**. The first leaves you stuck. The second tells you *what went wrong* and *what to do next*.

Tools should behave like the helpful vending machine. Claude decides its next step from the error you return, so a clear, categorised error lets it fix its input, retry later, choose another tool, or explain politely to the customer.

## Learn

### The tool execution lifecycle

1. Claude emits `tool_use` with arguments.
2. **Validate** arguments (types, formats, ranges, business preconditions).
3. Execute against the real system.
4. **Shape** the result (trim, normalise).
5. Return `tool_result` (success) or `tool_result` with `is_error: true` (failure).

### Error categories

| Category | Example | Retryable? | What Claude should do |
|---|---|---|---|
| `transient` | Timeout, 503 from backend | Yes (later) | Retry or tell user to wait |
| `validation` | `date` not ISO format; order ID has letters | After fixing input | Correct the argument and call again |
| `business` | Refund window (30 days) expired | No | Explain the policy / offer alternatives / escalate |
| `permission` | Agent not allowed to view payroll | No | Escalate or explain |
| `not_found` | Order 9999 does not exist | No (with same input) | Ask the user to check the number |

Return the category, a `retryable` flag and a human-readable explanation:

```json
{"error_category": "business", "retryable": false,
 "message": "Order 5521 was delivered 47 days ago; refunds are allowed within 30 days.",
 "customer_safe_message": "This order is outside our 30-day refund window.",
 "suggested_action": "Offer store credit or escalate if the customer disputes."}
```

> **Official:** In MCP, a tool result has an `isError` flag so the model can see and handle failures; on the Messages API the equivalent is `is_error: true` on the `tool_result` block.

### Empty is not an error

"No orders found for this email" is a **successful** call with an empty list. Flagging it as an error (or vice-versa: flagging a timeout as empty) misleads the agent.

### Validate early and specifically

Use JSON Schema (`strict: true`) for shape; validate meaning in code (does the date exist, is the amount positive, is the order in a refundable state). Return **all** validation problems at once so Claude can fix them in one retry.

## Real-world example

**REST API integration for a logistics company.** The `book_pickup` tool wrapped a carrier API that returned HTTP 400 with body `{"code": 17}`. The agent saw "Error 17" and retried 6 times. After mapping codes to categories (`17 → validation: postcode does not match city`), the agent asked the customer to confirm the postcode and succeeded on the next call. Average resolution time fell by 40%, and pointless retries vanished.

## Architecture

```
 tool_use ─▶ validate ──invalid──▶ {category: validation, fields: [...], retryable: after fix}
                │ok
                ▼
             execute ──timeout──▶ {category: transient, retryable: true}
                │       ──403────▶ {category: permission, retryable: false}
                │       ──rule───▶ {category: business, retryable: false, suggested_action}
                ▼
            shape result ─▶ tool_result (success; [] is a valid empty result)
```

## Python code

```python
import json
from datetime import date

class ToolError(Exception):
    def __init__(self, category: str, message: str, retryable: bool = False, **extra):
        super().__init__(message)
        self.payload = {"error_category": category, "retryable": retryable, "message": message, **extra}

def process_refund(order_id: str, amount: float, reason: str) -> dict:
    problems = []
    if not order_id.isdigit():
        problems.append("order_id must contain digits only")
    if amount <= 0:
        problems.append("amount must be greater than 0")
    if problems:                                                   # report ALL problems at once
        raise ToolError("validation", "; ".join(problems), retryable=True)
    order = ORDERS.get(order_id)
    if order is None:
        raise ToolError("not_found", f"Order {order_id} does not exist", suggested_action="ask customer to re-check")
    if (date.today() - order["delivered"]).days > 30:
        raise ToolError("business", "Outside the 30-day refund window",
                        customer_safe_message="This order is past our 30-day refund window.",
                        suggested_action="offer store credit or escalate")
    return {"refund_id": "R-" + order_id, "amount": amount}

def to_tool_result(tool_use_id: str, fn, **args) -> dict:
    try:
        return {"type": "tool_result", "tool_use_id": tool_use_id, "content": json.dumps(fn(**args))}
    except ToolError as e:
        return {"type": "tool_result", "tool_use_id": tool_use_id, "is_error": True,
                "content": json.dumps(e.payload)}
    except TimeoutError:
        return {"type": "tool_result", "tool_use_id": tool_use_id, "is_error": True,
                "content": json.dumps({"error_category": "transient", "retryable": True,
                                       "message": "Billing system timed out"})}
```

## Hands-on exercise

In `labs/daily/day05_tool_design.py`, implement `to_tool_result` for the three rewritten tools and run the offline test cases: each should produce the right category and retryable flag. Add one case where an empty search result must **not** be an error.

## Common mistakes

- Returning plain "Error" / "Operation failed".
- Raising exceptions that crash the loop instead of returning `is_error` results.
- Marking business-rule violations as retryable → the agent loops.
- Reporting validation problems one at a time.

## Exam tips

- Prefer options that return **structured metadata**: category, retryable flag, explanation.
- "Agent keeps retrying a request that can never succeed" → mark business/permission errors non-retryable and explain them.
- Distinguish access failures from valid empty results.

## Summary

Validate inputs early (schema + business logic), return failures as `is_error` results with a category, a retryable flag, a clear message and a suggested action, and keep "empty but successful" separate from "failed". Good errors let the model recover instead of looping or guessing.

**Knowledge check:** A refund is rejected because the 30-day window has passed. Which category and retryable value? (business, retryable = false.)
