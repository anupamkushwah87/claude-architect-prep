---
slug: coordinator-subagents
title: Coordinator and subagent (hub-and-spoke) orchestration
day: 3
domain: 1
objectives: ["1.2"]
subtopics: ["Coordinator and subagent architecture", "Hub-and-spoke patterns", "Context isolation between agents", "Iterative refinement by the coordinator", "Narrow decomposition risk"]
minutes: 35
last_reviewed: 2026-12-12
docs: ["https://www.anthropic.com/engineering/built-multi-agent-research-system", "https://code.claude.com/docs/en/sub-agents"]
---
## Simple explanation

Picture an airport control tower (the **hub**) and planes (the **spokes**). Planes never radio each other to arrange landings — every message goes through the tower. The tower sees everything, can spot conflicts and can re-route a plane if something goes wrong.

A **coordinator agent** is the tower. **Subagents** are the planes. Each subagent does one job in its own cockpit (its own isolated context) and reports back to the coordinator. The coordinator decides who does what, checks the reports, asks for more work if something is missing, and writes the final answer.

## Learn

### Responsibilities

| Coordinator | Subagent |
|---|---|
| Understand the request and decompose it | Do one well-defined job |
| Decide **which** subagents are needed (not always all) | Use only its scoped tools |
| Pass each subagent the context it needs | Return structured results (with sources) |
| Receive, check and merge results | Recover from local transient errors |
| Detect gaps and re-delegate (iterative refinement) | Report unresolvable errors with details |
| Handle errors and decide recovery | — |

### Why route everything through the hub?

- **Observability:** one place to log every delegation and result.
- **Consistent error handling:** the coordinator sees failures and decides retries or alternatives.
- **Control of information flow:** the coordinator decides what each subagent sees.

### Context isolation

A subagent starts with an empty conversation plus whatever the coordinator writes into its prompt. Benefits: focused attention, no context bloat. Cost: anything not passed is unknown to the subagent.

### Narrow decomposition — the classic failure

A coordinator asked about "the impact of AI on creative industries" splits the work into "AI in digital art", "AI in graphic design", "AI in photography". Every subagent does excellent work, yet the final report misses music, film, writing and games. **The root cause is the coordinator's decomposition**, not the subagents or the synthesis step.

Fixes: instruct the coordinator to enumerate the full scope before delegating, and to **evaluate the synthesis for gaps** and re-delegate (iterative refinement loop).

> **Instructor note:** Exam scenarios love asking for the *root cause* of incomplete multi-agent output. Trace the information flow: if every subagent did what it was told, the problem is what it was told.

## Real-world example

**Multi-agent research assistant for a pharma strategy team.** Question: "What are the main regulatory risks for launching drug X in the EU, US and Japan?"

1. Coordinator decomposes by region **and** by risk type (approval pathway, pricing/reimbursement, post-market surveillance).
2. Spawns three regional research subagents in parallel, each with web search + document tools.
3. Spawns an analysis subagent to compare findings.
4. Reviews the merged draft: notices no data on Japanese reimbursement → re-delegates a targeted search.
5. Synthesises the final report with sources.

Simple queries ("What is the EMA?") skip the full pipeline — the coordinator picks only what is needed.

## Architecture

```
                          ┌─────────────────────────┐
             user ───────▶│      COORDINATOR        │◀──── re-delegate on gaps
                          │ decompose · route · merge│      (iterative refinement)
                          └───┬────────┬────────┬───┘
         explicit context ▼   │        │        │   ▲ structured results + errors
                    ┌─────────▼┐ ┌─────▼────┐ ┌─▼────────┐
                    │ Search EU│ │ Search US│ │ Analysis │   each: own context,
                    └──────────┘ └──────────┘ └──────────┘   own tools
              ✗ no direct subagent-to-subagent channel
```

## Python code

```python
import json
import anthropic

client = anthropic.Anthropic()
MODEL = "claude-opus-5-5"

def call(system: str, user: str, max_tokens: int = 4000) -> str:
    r = client.messages.create(model=MODEL, max_tokens=max_tokens, system=system,
                               messages=[{"role": "user", "content": user}])
    return "".join(b.text for b in r.content if b.type == "text")

def plan(question: str) -> list[dict]:
    """Coordinator step 1: enumerate the FULL scope before delegating."""
    out = call("You plan research. First list every sub-area the question covers (be exhaustive), "
               "then return JSON: [{\"subtopic\": str, \"why\": str}]. JSON only.", question)
    return json.loads(out)

def research(subtopic: str, question: str) -> str:
    """Subagent: isolated context, receives only what it needs."""
    return call("You are a research subagent. Return findings as JSON list of "
                "{claim, evidence, source, date}. Say 'NO_DATA' if nothing reliable.",
                f"Overall question: {question}\nYour sub-topic: {subtopic}")

def find_gaps(question: str, draft: str) -> list[str]:
    """Coordinator step 3: evaluate the synthesis for missing coverage."""
    out = call("List sub-topics the draft fails to cover. JSON list of strings; [] if complete.",
               f"Question: {question}\nDraft:\n{draft}")
    return json.loads(out)

def coordinate(question: str, max_rounds: int = 2) -> str:
    findings = {p["subtopic"]: research(p["subtopic"], question) for p in plan(question)}
    for _ in range(max_rounds):
        draft = call("Synthesise a report. Keep every source.", json.dumps(findings))
        gaps = find_gaps(question, draft)
        if not gaps:
            return draft
        findings.update({g: research(g, question) for g in gaps})   # re-delegate
    return draft
```

(Production code should use structured outputs instead of "JSON only" instructions — see Day 12. The lab version runs subagents in parallel.)

## Hands-on exercise

Run `labs/daily/day03_coordinator.py --offline`. The scripted planner deliberately decomposes too narrowly. Observe that the gap check catches it and re-delegates. Then remove the gap-check step and compare the final report coverage.

## Common mistakes

- Blaming the synthesis agent for missing topics that were never delegated.
- Letting subagents communicate directly ("peer-to-peer") — loses observability and error handling.
- Always running every subagent regardless of the query.
- Passing the coordinator's whole history to each subagent (wasteful) or nothing at all (uninformed).

## Exam tips

- Root-cause questions: check decomposition first when coverage is incomplete but each subagent's output is good.
- "All communication through the coordinator" is the standard hub-and-spoke rule.
- Iterative refinement = coordinator evaluates output, finds gaps, re-delegates, re-synthesises.

## Summary

In hub-and-spoke orchestration the coordinator decomposes, delegates, passes context explicitly, merges results, and loops back on gaps; subagents work in isolated contexts with scoped tools and never talk to each other directly. Incomplete coverage with good subagent output usually means the decomposition was too narrow.

**Knowledge check:** Every subagent produced accurate output but the report misses two whole areas. Where do you look first? (The coordinator's decomposition.)
