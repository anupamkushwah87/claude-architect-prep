---
slug: exam-strategy
title: Exam strategy, final review and readiness
day: 14
domain: 1
objectives: ["1.1", "2.1", "3.1", "4.1", "5.1"]
subtopics: ["Exam format", "Scenario reading technique", "Eliminating distractors", "Time management", "Using your mock results honestly"]
minutes: 30
last_reviewed: 2026-12-12
docs: ["https://docs.claude.com/en/docs/agents-and-tools/tool-use/overview", "https://code.claude.com/docs/en/overview", "https://modelcontextprotocol.io/docs/getting-started/intro"]
---
## Simple explanation

The exam is not a memory test of API trivia. It gives you a **realistic situation** (a support agent, a CI pipeline, an extraction system) and asks which design decision a careful architect would make. Your job today: practise reading scenarios, spotting what the question is *really* about, and eliminating answers that sound good but don't fix the root cause.

## Learn

### Format (verify on the official exam guide before booking)

| Item | Detail used by this platform |
|---|---|
| Questions | 60, multiple choice and multiple response |
| Time | 120 minutes (≈2 minutes per question) |
| Scoring | Scaled score; 720/1000 is the published passing reference |
| Scenarios | Questions are grouped around a set of realistic scenarios |

> **Instructor note:** Our mock percentages are **not** convertible to the official scaled score. Use them to find weak domains, not to predict your exact result.

### Reading technique

1. **Read the last sentence first** — what is being asked (root cause? best first step? most reliable?).
2. **Underline the constraint words** — "must always", "deterministic", "compliance", "lowest cost", "without changing the app".
3. **Classify the problem** — is it *reliability* (needs code enforcement/hooks), *context* (needs isolation/summaries/case facts), *format* (structured outputs/schema), *interface* (tool descriptions), or *configuration* (CLAUDE.md/rules/settings)?
4. **Eliminate distractors** using the patterns below.

### Distractor patterns that are usually wrong

| Distractor | Why it's usually wrong |
|---|---|
| "Add stronger wording to the prompt" for a must-always rule | Prompts are probabilistic; compliance needs programmatic enforcement |
| "Switch to a larger model" | Rarely fixes a design flaw (bad tool descriptions, missing context) |
| "Give every agent all tools" | Worse tool selection, less safety |
| "Increase max_tokens / context" for degradation | Doesn't solve lost-in-the-middle or noisy history |
| "Let the subagent see the coordinator's history automatically" | Subagents don't inherit context; pass it explicitly |
| "Parse the model's free text with regex" | Use structured outputs / tool schemas |
| "Return an empty result when the tool fails" | Hides failures; return structured errors |
| "Retry the same request forever" | Retry only with feedback, bounded; escalate after |

### Time management

- First pass: answer everything you're ≥70% sure of; flag the rest (~80 min).
- Second pass: flagged questions (~30 min).
- Final 10 minutes: make sure nothing is blank — unanswered = wrong.

### Multiple-response questions

Each option is a true/false judgement. Select exactly the number requested. Don't add a "probably true" extra.

## Real-world example

A scenario says: "The CI review job sometimes posts duplicate comments and occasionally fails to parse the model's output." The two problems map to two objectives: **deduplicate against existing comments** (3.6) and **use `--output-format json` with a JSON schema** (3.6/4.3). The distractor "ask Claude in the prompt to never repeat comments" addresses neither reliably.

## Architecture

```
 Scenario text ─▶ What is asked? ─▶ Constraint words ─▶ Problem class
                                                        ├─ reliability → hooks / code gates
                                                        ├─ context     → isolation / summaries / case facts
                                                        ├─ format      → schemas / structured outputs
                                                        ├─ interface   → tool descriptions / errors
                                                        └─ config      → CLAUDE.md / rules / settings / MCP scope
                                         ─▶ eliminate distractors ─▶ choose root-cause fix
```

## Python code

A tiny self-check you can run on your mock results export (the Analytics page offers the same data):

```python
def study_plan(domain_scores: dict[str, float], weights: dict[str, float], threshold: float = 0.72) -> list[str]:
    """Rank domains by (gap below threshold) x (exam weight)."""
    gaps = []
    for d, score in domain_scores.items():
        gap = max(0.0, threshold - score)
        gaps.append((gap * weights[d], d, score))
    gaps.sort(reverse=True)
    return [f"{d}: {score:.0%} (priority {p:.3f})" for p, d, score in gaps if p > 0]

print(study_plan(
    {"D1": 0.68, "D2": 0.80, "D3": 0.61, "D4": 0.75, "D5": 0.55},
    {"D1": 0.27, "D2": 0.18, "D3": 0.20, "D4": 0.20, "D5": 0.15},
))
```

Line by line: compute each domain's shortfall below your target, multiply by its exam weight (a 10-point gap in a 27% domain matters more than in a 15% domain), and sort so your highest-impact review comes first.

## Hands-on exercise

Take Mock Exam 1 under real conditions (120 minutes, no notes). On the results page, open every wrong answer, write one sentence naming the *problem class* you missed, and run `study_plan()` on your domain scores. Spend the remaining time on the top two domains' revision sheets.

## Common mistakes

- Treating a mock percentage as a predicted scaled score.
- Spending 6+ minutes on one question.
- Choosing "prompt harder" for deterministic requirements.
- Selecting more options than requested in multiple-response items.

## Exam tips

- Look for the **root-cause** fix, not a mitigation.
- Deterministic requirement → code/hook enforcement. Format requirement → schema. Context problem → isolation/summaries/explicit passing.
- Never leave a question blank.

## Summary

Read the ask first, note constraints, classify the problem, eliminate familiar distractors, manage time with two passes, and use mock results to direct revision — not as a score prediction. Completing this course does not guarantee a pass; honest practice results are your best guide.

**Knowledge check:** A requirement says refunds over $500 *must always* get manager approval. Which problem class and fix? (Reliability → programmatic gate/hook, not prompt wording.)
