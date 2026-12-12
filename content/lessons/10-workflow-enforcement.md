---
slug: workflow-enforcement
title: Programmatic enforcement, prerequisite gates and handoffs
day: 4
domain: 1
objectives: ["1.4"]
subtopics: ["Prerequisite gates", "Prompt guidance vs programmatic enforcement", "Multi-concern requests", "Structured handoff summaries"]
minutes: 35
last_reviewed: 2026-12-12
docs: ["https://www.anthropic.com/engineering/building-effective-agents", "https://docs.claude.com/en/docs/agents-and-tools/tool-use/implement-tool-use"]
---
## Simple explanation

At a bank counter, the teller's computer **will not open the withdrawal screen until the customer's ID has been scanned**. Nobody relies on the teller *remembering* to check ID — the system makes it impossible to skip. That is a **prerequisite gate**.

Agents need the same thing for critical steps: the `process_refund` tool should **refuse to run** until `verify_identity` has succeeded in this conversation. And when the agent must hand a case to a human, it should pass a tidy **handoff note** — like a nurse's shift-change summary — instead of making the human read the whole transcript.

## Learn

### Probabilistic vs deterministic compliance

Prompts influence behaviour; they do not guarantee it. When a mistake would cost money, break the law or harm a customer, enforce the rule in code.

| Requirement | Enforcement |
|---|---|
| "Be friendly and concise" | Prompt |
| "Verify identity before any account change" | Gate in code |
| "Refunds above $500 need approval" | Hook / gate in code |
| "Prefer the knowledge base before web search" | Prompt (+ tool descriptions) |

### Implementing a prerequisite gate

Keep **session state** outside the model (e.g. `state["verified_customer_id"]`). In the tool dispatcher, before running a protected tool, check the state. If unmet, return an **error result** explaining what must happen first. The model reads it and calls the prerequisite tool.

### Multi-concern requests

"I was double-charged, my address is wrong, and I want to cancel my subscription." Decompose into separate concerns, investigate them (in parallel where independent — shared context like customer ID first), then give **one unified resolution**. Do not answer only the first concern.

### Structured handoffs

When escalating, the human agent usually does **not** see the transcript. A handoff should include:

| Field | Example |
|---|---|
| Customer ID / verified? | C-88, verified via e-mail + last 4 digits |
| Issue summary | Duplicate $49 charge on order 5521 |
| Root cause found | Payment gateway retry created two captures |
| Actions taken | Refunded one charge (R-301) |
| Open question / why escalated | Customer requests compensation beyond policy |
| Recommended next step | Approve $10 goodwill credit or decline |

## Real-world example

**Customer support resolution agent at a telecom.** Logs showed the agent occasionally changed SIM settings after the customer only *claimed* an identity ("I'm the account holder, trust me"). Adding "ALWAYS verify identity first" in bold to the system prompt reduced but did not eliminate it. The fix: `change_sim`, `process_refund` and `update_address` check `state.verified`; if false they return `{"error": "identity_not_verified", "next_step": "call verify_identity"}`. Violations dropped to zero, and tests could assert it.

## Architecture

```
 Claude ─▶ tool_use process_refund ─▶ Dispatcher ──▶ gate: state.verified?
                                              │ no                     │ yes
                                              ▼                        ▼
                    tool_result is_error "verify first"           run refund
                                              │
 Claude ─▶ tool_use verify_identity ─▶ success → state.verified = True
 Claude ─▶ tool_use process_refund  ─▶ gate passes → refund executed

 Escalation: Claude ─▶ escalate_to_human(handoff={customer_id, issue, root_cause, actions, ask})
```

## Python code

```python
import json

class Session:
    def __init__(self):
        self.verified_customer: str | None = None

PROTECTED = {"process_refund", "update_address", "change_sim"}

def verify_identity(session: Session, email: str, last4: str) -> dict:
    ok = crm_check(email, last4)                       # your real check
    if ok:
        session.verified_customer = ok["customer_id"]
        return {"verified": True, "customer_id": ok["customer_id"]}
    return {"verified": False}

def dispatch(session: Session, name: str, args: dict, tool_use_id: str) -> dict:
    if name in PROTECTED and session.verified_customer is None:       # PREREQUISITE GATE
        return {"type": "tool_result", "tool_use_id": tool_use_id, "is_error": True,
                "content": json.dumps({"error": "identity_not_verified",
                                       "next_step": "Call verify_identity with the customer's "
                                                    "email and last 4 digits of the card first."})}
    result = TOOLS[name](session, **args) if name == "verify_identity" else TOOLS[name](**args)
    return {"type": "tool_result", "tool_use_id": tool_use_id, "content": json.dumps(result)}

ESCALATE_TOOL = {
    "name": "escalate_to_human",
    "description": "Hand the case to a human agent who will NOT see this conversation. "
                   "Use when the customer asks for a human, policy does not cover the request, "
                   "or you cannot make progress. Fill every field.",
    "input_schema": {"type": "object", "properties": {
        "customer_id": {"type": ["string", "null"]},
        "verified": {"type": "boolean"},
        "issue_summary": {"type": "string"},
        "root_cause": {"type": "string"},
        "actions_taken": {"type": "array", "items": {"type": "string"}},
        "reason_for_escalation": {"type": "string"},
        "recommended_next_step": {"type": "string"}},
        "required": ["verified", "issue_summary", "actions_taken", "reason_for_escalation"]},
}
```

## Hands-on exercise

`labs/daily/day04_hooks_and_gates.py --offline` contains a scripted model that tries `process_refund` first. Verify the gate blocks it, the model then calls `verify_identity`, and the refund succeeds. Then write a unit test asserting that a refund **cannot** run on an unverified session regardless of what the model does.

## Common mistakes

- Thinking stronger prompt wording ("MUST", capitals) equals enforcement.
- Gating in the prompt but not in the tool layer — a jailbreak or model slip bypasses it.
- Escalating with "see transcript" — the human may not have it.
- Handling only the first concern of a multi-concern request.

## Exam tips

- The scenario mentions a business rule that was **occasionally violated** despite instructions → choose code-level enforcement.
- Handoff questions: pick the option with a **structured summary** (ID, root cause, actions, recommendation).
- Few-shot examples improve judgement but still do not guarantee compliance.

## Summary

Use prompts for guidance and code for guarantees. Prerequisite gates keep session state outside the model and refuse protected tools until required steps succeed, returning an actionable error. Decompose multi-concern requests, then resolve them together; escalate with a structured handoff a human can act on without the transcript.

**Knowledge check:** Where should the "verify before refund" rule live to be guaranteed? (In the tool dispatcher / hook, as a gate.)
