---
slug: single-vs-multi-agent
title: Single-agent vs multi-agent architecture
day: 1
domain: 1
objectives: ["1.2", "1.6"]
subtopics: ["Single-agent architecture", "Multi-agent architecture", "Choosing the right architecture"]
minutes: 25
last_reviewed: 2026-12-12
docs: ["https://www.anthropic.com/engineering/built-multi-agent-research-system", "https://www.anthropic.com/engineering/building-effective-agents"]
---
## Simple explanation

A **single agent** is one skilled employee who handles a task from start to finish with a few tools. A **multi-agent system** is a small team: a **manager** (coordinator) splits the job, hands pieces to **specialists** (subagents), collects their reports and writes the final answer.

A team is great when the work is big and splits into independent parts — like researching ten companies at once. A team is wasteful when one person could do it in a few minutes, because every hand-off costs time and money, and things get lost between people.

## Learn

### Why multi-agent systems exist

1. **Context limits.** One agent that reads 200 documents fills its context window and starts losing details. Subagents each read a slice in their **own fresh context** and return only a summary.
2. **Parallelism.** Independent sub-questions can be investigated at the same time.
3. **Specialisation.** Each subagent gets a focused prompt and only the tools it needs, which improves tool selection.

### Costs

- More tokens (each subagent has its own prompt and history).
- Coordination complexity: the coordinator must pass context explicitly and merge results.
- Information loss at hand-offs unless results are structured.

### Decision table

| Situation | Better choice |
|---|---|
| A handful of tool calls, one topic | Single agent |
| Steps known in advance | Workflow (code-driven), maybe one agent per step |
| Broad research, many independent sub-topics | Coordinator + parallel subagents |
| Verbose exploration that would flood the main context | Subagent for exploration, main agent keeps the summary |
| Strict sequence with compliance rules | Single agent or workflow + programmatic gates |

> **Official (concept):** In a coordinator–subagent ("hub-and-spoke") design the coordinator handles decomposition, delegation, aggregation and all communication; subagents work in isolated contexts.

## Real-world example

**Enterprise data analysis assistant.** A finance team asks: "Why did EMEA margin fall in Q3?"

- Single-agent version: one agent queries sales, costs, FX and returns tables one by one. Works, but after 30 large query results its context is crowded.
- Multi-agent version: the coordinator spawns three subagents in parallel — *Revenue analyst*, *Cost analyst*, *FX analyst* — each with only its own database tools. Each returns a short structured finding with figures and sources. The coordinator merges them into one explanation.

The multi-agent version is justified here because the sub-questions are **independent** and **data-heavy**. For "What was EMEA revenue in Q3?" a single tool call is enough.

## Architecture

```
 Single agent                               Hub-and-spoke multi-agent
 ┌─────────┐  tools: A B C D               ┌──────────────┐
 │  Agent  │──────────────▶ systems        │ Coordinator  │  (decompose, delegate, merge)
 └─────────┘                               └──┬─────┬───┬─┘
                                              │     │   │   context passed EXPLICITLY
                                       ┌──────▼┐ ┌──▼───┐ ┌▼──────┐
                                       │Sub A  │ │Sub B │ │Sub C  │  isolated contexts,
                                       │tools A│ │tools B│ │tools C│ scoped tools
                                       └───────┘ └──────┘ └───────┘
                     Subagents never talk to each other directly — everything flows via the hub.
```

## Python code

A conceptual skeleton (full version in the Day 3 lab). Each subagent is just a separate `messages.create` conversation with its own system prompt — that is what "isolated context" means in code.

```python
import anthropic
from concurrent.futures import ThreadPoolExecutor

client = anthropic.Anthropic()
MODEL = "claude-opus-5-5"

def run_subagent(role: str, task: str) -> str:
    """A subagent = a brand-new conversation. It sees ONLY what we put in `task`."""
    resp = client.messages.create(
        model=MODEL, max_tokens=4000,
        system=f"You are the {role}. Return 3-5 bullet findings with figures.",
        messages=[{"role": "user", "content": task}],        # no coordinator history leaks in
    )
    return "".join(b.text for b in resp.content if b.type == "text")

question = "Why did EMEA margin fall in Q3?"
tasks = {
    "revenue analyst": f"{question} Focus only on revenue drivers. Data: <revenue table here>",
    "cost analyst":    f"{question} Focus only on cost drivers. Data: <cost table here>",
}
with ThreadPoolExecutor() as pool:                                   # independent -> run in parallel
    findings = dict(zip(tasks, pool.map(lambda kv: run_subagent(*kv), tasks.items())))

summary = client.messages.create(                                   # coordinator merges
    model=MODEL, max_tokens=4000,
    messages=[{"role": "user", "content": f"Question: {question}\nFindings: {findings}\nWrite a 5-line answer."}],
)
```

Notice: the coordinator must **copy the relevant data into each task** — subagents cannot see anything else.

## Hands-on exercise

For each scenario, choose *single agent*, *workflow* or *multi-agent*, and name the main risk of your choice:
1. Summarise one 10-page contract.
2. Compare 12 competitors' pricing pages and produce a matrix.
3. Process a refund that always requires identity check → eligibility check → refund.
4. Explore an unfamiliar 400-file codebase and then fix one bug.

(Suggested: 1 single call; 2 multi-agent, risk = inconsistent formats → use structured output; 3 workflow/single agent with programmatic gates; 4 subagent for exploration + main agent for the fix.)

## Common mistakes

- Assuming subagents automatically know what the coordinator knows. They do not.
- Letting subagents call each other directly — you lose observability and error handling.
- Using multi-agent designs for small, sequential tasks: more cost, more failure points, no benefit.
- Giving every subagent every tool "just in case" — selection accuracy drops.

## Exam tips

- Keywords that favour multi-agent: *broad*, *independent sub-topics*, *parallel*, *large volume of sources*, *keep the main context clean*.
- Keywords that favour single agent/workflow: *strict order*, *always*, *compliance*, *small*.
- If an answer choice says subagents "share memory" or "inherit the conversation", it is wrong for the standard design.

## Summary

Single agents are simpler and cheaper; multi-agent hub-and-spoke systems help when work is broad, parallelisable or would overflow one context. The coordinator decomposes, delegates, passes context explicitly and merges results; subagents run in isolated contexts with scoped tools.

**Knowledge check:** Why does a subagent need the data copied into its prompt? (Because it starts with an empty, isolated context.)
