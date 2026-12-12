---
slug: multi-pass-review
title: Multi-instance and multi-pass review architectures
day: 12
domain: 4
objectives: ["4.6"]
subtopics: ["Self-review limitations", "Independent reviewer instances", "Per-file and integration passes", "Verification passes with confidence"]
minutes: 25
last_reviewed: 2026-12-12
docs: ["https://www.anthropic.com/engineering/building-effective-agents", "https://code.claude.com/docs/en/best-practices"]
---
## Simple explanation

Proof-reading your own essay right after writing it is hard: your brain "sees" what you meant, not what you wrote. A **friend who never saw your draft** spots the mistakes quickly.

Claude has the same blind spot. A session that just generated code still has its own reasoning in context and tends to agree with itself. A **separate, independent instance** — without the generator's reasoning — makes a better reviewer.

## Learn

### Why self-review is weak

- The generating session's context contains its assumptions and justifications.
- It is primed to confirm its earlier decisions.
- "Now review your work carefully" prompts help a little but don't remove the bias.

### Patterns

| Pattern | How | Good for |
|---|---|---|
| **Independent reviewer** | New session/instance gets only the artifact (diff, document) + criteria | Code review, document QA |
| **Per-file passes + integration pass** | Review each unit alone, then a pass for cross-unit issues | Large PRs, multi-section documents |
| **Verification pass** | Second pass checks each finding and attaches confidence/evidence | Reducing false positives before posting |
| **Specialised reviewers** | Separate instances for security, correctness, tests | High-stakes code |

### Confidence and routing

Ask the verifier to output, per finding: `confirmed: bool`, `confidence: high|medium|low`, `evidence: file:line`. Post only confirmed high/medium; send low-confidence findings to a human or drop them. (Calibrate confidence against labelled data — Day 13.)

## Real-world example

**Software development agent with a review stage.** The generator session writes a migration and claims it is safe. An independent reviewer instance (fresh context, criteria: data loss, locking, reversibility) flags that the migration rewrites a 200-million-row table without batching. A verification pass confirms with evidence. The generator never flagged it because its own plan had "assumed small table".

## Architecture

```
 Generator session ──artifact only──▶ Independent reviewer(s) ──findings──▶ Verifier pass
      (its reasoning stays here)        security | correctness | tests        confirmed? confidence?
                                                                              │ high/med ─▶ post
                                                                              │ low ─▶ human / drop
 Large change: per-file reviewers (parallel) ─▶ integration reviewer (cross-file)
```

## Python code

```python
import json
import anthropic

client = anthropic.Anthropic()
MODEL = "claude-opus-5-5"

FINDINGS_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["findings"],
    "properties": {"findings": {"type": "array", "items": {"type": "object", "additionalProperties": False,
        "required": ["file", "line", "issue", "severity"],
        "properties": {"file": {"type": "string"}, "line": {"type": "integer"},
                       "issue": {"type": "string"}, "severity": {"enum": ["critical", "major", "minor"]}}}}}}

def structured(system: str, content: str, schema: dict) -> dict:
    r = client.messages.create(model=MODEL, max_tokens=8000, system=system,
                               output_config={"format": {"type": "json_schema", "schema": schema}},
                               messages=[{"role": "user", "content": content}])
    return json.loads(next(b.text for b in r.content if b.type == "text"))

def independent_review(diff: str) -> list[dict]:
    # Fresh request: the reviewer never sees the generator's conversation or reasoning.
    return structured("You review diffs for correctness and security. Report only concrete defects.",
                      f"<diff>\n{diff}\n</diff>", FINDINGS_SCHEMA)["findings"]

VERIFY_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["confirmed", "confidence", "evidence"],
                 "properties": {"confirmed": {"type": "boolean"}, "confidence": {"enum": ["high", "medium", "low"]},
                                "evidence": {"type": "string"}}}

def verify(diff: str, finding: dict) -> dict:
    v = structured("Check whether this finding is real. Quote the exact code as evidence.",
                   f"<diff>\n{diff}\n</diff>\n<finding>{json.dumps(finding)}</finding>", VERIFY_SCHEMA)
    return {**finding, **v}

def review(diff: str) -> list[dict]:
    checked = [verify(diff, f) for f in independent_review(diff)]
    return [f for f in checked if f["confirmed"] and f["confidence"] != "low"]
```

## Hands-on exercise

Using the Day 10 CI lab, add a verification pass that drops findings whose evidence quote is not found in the diff (a cheap, deterministic hallucination check). Measure how many findings it removes on the offline sample.

## Common mistakes

- Asking the same session that wrote the code to review it, and treating that as independent.
- Passing the generator's reasoning to the reviewer ("here's why I did it") — it re-introduces the bias.
- One giant review pass for a large change.
- Posting unverified, low-confidence findings.

## Exam tips

- "Self-review missed obvious issues" → use an **independent instance** without the generator's context.
- Large multi-file review → per-file passes + integration pass.
- Reduce false positives → verification pass with evidence/confidence.

## Summary

Self-review inside the generating session is limited because it retains its own reasoning. Use independent reviewer instances given only the artifact and criteria, split big reviews into per-unit and integration passes, and add verification passes with evidence and confidence before acting on findings.

**Knowledge check:** Why is a fresh reviewer instance better than "review your own code" in the same session? (It lacks the generator's assumptions and reasoning, so it doesn't just confirm them.)
