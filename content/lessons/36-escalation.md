---
slug: escalation
title: Escalation and ambiguity resolution
day: 13
domain: 5
objectives: ["5.2"]
subtopics: ["Human escalation", "Escalation triggers", "Unreliable triggers (sentiment, self-reported confidence)", "Ambiguity resolution", "Handling incomplete context"]
minutes: 30
last_reviewed: 2026-12-12
docs: ["https://docs.claude.com/en/docs/about-claude/use-case-guides/customer-support-chat", "https://www.anthropic.com/engineering/building-effective-agents"]
---
## Simple explanation

A good front-desk employee knows when to call the manager: the customer **asks for the manager**, the request is **outside policy**, or they **can't make progress**. They don't call the manager just because a customer sounds annoyed about something they can fix in a minute. And if two customers named "J. Smith" are in the system, they **ask for the account number** instead of guessing.

## Learn

### Reliable escalation triggers

| Trigger | Example | Action |
|---|---|---|
| **Explicit request for a human** | "I want to talk to a person." | Escalate **immediately** — don't try one more fix first |
| **Policy gap or exception** | Request not covered by policy, or needs an exception | Escalate with a structured handoff |
| **Cannot make progress** | Tools keep failing, information unavailable, loop detected | Escalate |
| **Regulated / high-impact action** | Large payouts, legal threats, safety issues | Escalate per policy (often enforced in code) |

### Unreliable triggers

| Trigger | Why it's unreliable |
|---|---|
| Customer sentiment ("sounds angry") | Frustrated customers often just want the problem fixed; sentiment doesn't measure case complexity |
| Model's self-reported confidence ("I'm 60% sure") | Not calibrated; the model can be confidently wrong or needlessly unsure |

> **Instructor note:** For frustrated customers whose issue is in scope and who haven't asked for a human: acknowledge the frustration, then resolve. Escalate if they then ask for a human or resolution fails.

### Make criteria explicit

Write escalation criteria in the system prompt **with few-shot examples** of escalate / don't-escalate decisions, and enforce the critical ones in code (e.g. the `process_refund` hook routes amounts over a limit to `escalate_to_human`).

### Ambiguity resolution

- **Multiple matches** (two customers with the same name): ask for an additional identifier (email, order number, postcode). Never pick one with a heuristic like "most recent".
- **Incomplete context**: ask a targeted clarifying question instead of assuming.
- **Conflicting information** from tools: surface the conflict rather than silently choosing.

## Real-world example

**Insurance claims processing agent.** Original rule: "escalate if the claimant seems upset or you are unsure." Result: 38% of claims escalated, many trivial; meanwhile a claim for a policy-excluded event was confidently approved. New rules: escalate on explicit request, coverage questions the policy text doesn't answer, payouts above the authority limit (enforced in a hook), or three failed attempts to retrieve required documents. Escalations fell to 9% and the excluded-event error disappeared because "not covered by the policy text" became an explicit trigger.

## Architecture

```
 message ─▶ explicit human request? ──yes──▶ escalate NOW (structured handoff)
                 │ no
                 ▼
          in scope & resolvable? ──no (policy gap)──▶ escalate
                 │ yes
                 ▼
          identity/entity ambiguous? ──yes──▶ ask for another identifier
                 │ no
                 ▼
          attempt resolution ──stuck after N tries──▶ escalate
                 │ success
                 ▼ resolve (acknowledge frustration if present)
```

## Python code

```python
ESCALATION_POLICY = """Escalate to a human (call escalate_to_human) ONLY when:
1. The customer explicitly asks for a human/manager/person. Do this immediately.
2. The request needs a policy exception or is not covered by the policy text provided.
3. You cannot make progress: required information is unavailable after 2 attempts, or tools keep failing.
Do NOT escalate merely because the customer is frustrated: acknowledge it and solve the problem if it is in scope.
If several customers match, ask for the email address or an order number. Never guess.

<examples>
<example>Customer: "This is ridiculous, my package is late AGAIN!" (tracking shows delivery tomorrow)
Decision: resolve — apologise, give tracking info, offer delivery-delay credit per policy.</example>
<example>Customer: "Stop. Get me a real person."
Decision: escalate immediately with a handoff summary.</example>
<example>Customer: "Can you waive the cancellation fee because my father passed away?" (policy has no bereavement clause)
Decision: escalate — policy exception.</example>
</examples>"""

def lookup_customer(name: str, crm) -> dict:
    matches = crm.find_by_name(name)
    if len(matches) > 1:                                  # ambiguity -> ask, don't guess
        return {"status": "ambiguous", "matches": len(matches),
                "next_step": "Ask the customer for their email address or an order number."}
    if not matches:
        return {"status": "not_found"}
    return {"status": "ok", "customer": matches[0]}
```

## Hands-on exercise

The Day 13 lab includes 10 scripted customer messages. Label each: resolve, ask for clarification, or escalate — then run the checker. Pay special attention to the frustrated-but-resolvable message and the "two John Smiths" message.

## Common mistakes

- Escalating on sentiment or self-reported confidence.
- "One more try" after an explicit request for a human.
- Picking the most likely of several matching records.
- Escalating without a handoff summary.

## Exam tips

- Explicit request for a human → escalate immediately.
- Sentiment/confidence-based triggers are distractors.
- Multiple matches → ask for more identifiers.
- Escalation rules → explicit criteria + few-shot examples; critical thresholds in code.

## Summary

Escalate on explicit requests, policy gaps/exceptions and lack of progress — not on sentiment or the model's self-rated confidence. Resolve in-scope issues for frustrated customers, ask for identifiers when matches are ambiguous, define criteria with examples, and enforce high-impact thresholds in code.

**Knowledge check:** A polite customer says "I'd like to speak to a human, please," but the agent could easily fix the issue. What should it do? (Escalate — honour the explicit request.)
