---
slug: error-propagation
title: Error propagation across multi-agent systems
day: 4
domain: 5
objectives: ["5.3", "2.2"]
subtopics: ["Structured error context", "Access failure vs empty result", "Partial results and coverage annotations", "Local recovery vs propagation"]
minutes: 30
last_reviewed: 2026-12-12
docs: ["https://www.anthropic.com/engineering/built-multi-agent-research-system", "https://modelcontextprotocol.io/specification/2025-06-18/server/tools"]
---
## Simple explanation

Imagine three researchers report back to their manager. Researcher A says "found 4 sources". Researcher B says "found nothing". Researcher C's library was **closed**, so they also say "found nothing".

B and C said the same words but mean very different things. B's "nothing" is a real answer — there is no evidence. C's "nothing" means *we don't know*. If the manager treats both the same, the final report will confidently say "no evidence exists" when actually nobody looked.

Good error propagation means each worker reports **what happened, what they tried, what they got and what else could be done**, so the manager can decide wisely.

## Learn

### Two anti-patterns

| Anti-pattern | Result |
|---|---|
| **Silent suppression** — catch the error, return empty/"success" | Coordinator draws wrong conclusions ("no data") |
| **Abort everything** — one failure kills the whole workflow | Good partial work is thrown away |

### What a structured error should contain

```json
{"status": "error", "error_type": "timeout", "retryable": true,
 "attempted": {"tool": "web_search", "query": "EU drug pricing 2026", "attempts": 3},
 "partial_results": [{"claim": "...", "source": "..."}],
 "alternatives": ["try the EMA document tool", "narrow the date range"]}
```

### Access failure vs valid empty result

| | Access failure | Valid empty result |
|---|---|---|
| Meaning | We could not look | We looked; nothing matches |
| Tool response | `is_error: true`, category (timeout/permission/…) | Success with `results: []` |
| Coordinator action | Retry/alternate source/annotate gap | Report "no evidence found" |

### Recover locally, propagate the rest

Subagents should retry transient failures themselves. Only unresolved problems travel upward — with full context — so the coordinator can choose: retry with a different source, continue with partial results, or ask a human.

### Coverage annotations in the final output

When synthesis proceeds with gaps, the report should say so: "Japan reimbursement: **not covered** (source unavailable — PMDA site timed out)". Honest gaps beat confident errors.

## Real-world example

**Multi-agent research assistant.** The web-search subagent times out on 2 of 6 queries. Version 1 (bad) returns an empty list, and the final report states "no published studies on topic X". A stakeholder later finds three studies. Version 2 (good) returns structured errors for the two queries with partial results for the others; the coordinator retries one query via a different tool, and the final report marks the remaining gap explicitly.

## Architecture

```
 Subagent                           Coordinator                         Report
 ┌──────────────┐  structured   ┌──────────────────────┐   ┌──────────────────────────┐
 │ try → retry  │─────error────▶│ decide: retry other  │──▶│ findings + COVERAGE NOTES │
 │ (transient)  │  + partial    │ source / continue w/ │   │ "Region JP: not covered   │
 └──────────────┘   results     │ partial / escalate   │   │  (source unavailable)"    │
                                └──────────────────────┘   └──────────────────────────┘
```

## Python code

```python
from dataclasses import dataclass, field, asdict

@dataclass
class SubResult:
    subtopic: str
    status: str                                   # "ok" | "empty" | "error"
    findings: list = field(default_factory=list)
    error_type: str | None = None                 # timeout | permission | validation | ...
    retryable: bool = False
    attempted: dict = field(default_factory=dict)
    alternatives: list = field(default_factory=list)

def search_subagent(subtopic: str, query: str) -> SubResult:
    for attempt in range(1, 4):                   # local recovery for transient errors
        try:
            hits = web_search(query)              # your tool
            return SubResult(subtopic, "ok" if hits else "empty", findings=hits,
                             attempted={"query": query, "attempts": attempt})
        except TimeoutError:
            continue
        except PermissionError:
            return SubResult(subtopic, "error", error_type="permission", retryable=False,
                             attempted={"query": query, "attempts": attempt},
                             alternatives=["use licensed document store"])
    return SubResult(subtopic, "error", error_type="timeout", retryable=True,
                     attempted={"query": query, "attempts": 3}, alternatives=["try archive_search"])

def coverage_notes(results: list[SubResult]) -> list[str]:
    notes = []
    for r in results:
        if r.status == "empty":
            notes.append(f"{r.subtopic}: searched, no evidence found")
        elif r.status == "error":
            notes.append(f"{r.subtopic}: NOT COVERED ({r.error_type}; tried {r.attempted})")
    return notes
```

## Hands-on exercise

Modify `labs/projects/research_assistant` so one subagent raises a permission error. Check that (1) the coordinator does not retry it, (2) the report includes a coverage note, and (3) the other subtopics are still reported.

## Common mistakes

- Returning `[]` on failure ("no results") — indistinguishable from a real empty result.
- Generic messages like "Operation failed" that give the coordinator nothing to act on.
- Propagating every transient blip instead of retrying locally.
- Killing the entire pipeline because one of many sources failed.

## Exam tips

- Look for options that preserve **partial results** and **structured error context**.
- "Search returned nothing, so the report said no evidence" → distinguish access failures from empty results.
- Both "suppress silently" and "terminate the whole workflow" are wrong in typical scenarios.

## Summary

Propagate errors as structured data (type, retryable, what was attempted, partial results, alternatives). Recover transient failures locally; escalate the rest. Distinguish "could not look" from "looked and found nothing", and annotate coverage gaps in the final output instead of hiding them.

**Knowledge check:** A subagent's database query fails with a permission error. What should it return? (A structured, non-retryable error with what it attempted and alternatives — not an empty result.)
