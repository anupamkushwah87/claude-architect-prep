---
slug: subagent-context-passing
title: Spawning subagents and passing context
day: 3
domain: 1
objectives: ["1.3"]
subtopics: ["Task delegation", "Agent-to-agent communication", "Parallel versus sequential execution", "Agent definitions and the Task/Agent tool", "Structured hand-off formats"]
minutes: 35
last_reviewed: 2026-12-12
docs: ["https://docs.claude.com/en/api/agent-sdk/subagents", "https://code.claude.com/docs/en/sub-agents"]
---
## Simple explanation

Delegating to a subagent is like briefing a contractor who has **never met you and cannot read your e-mails**. If you say "finish the report", they have no idea which report, which sources you already checked, or what "finished" looks like. A good brief includes: the goal, what is already known (with where it came from), what counts as done, and what to send back.

If several contractors can work independently, you brief them **all at once** so they work in parallel, instead of waiting for each one to finish.

## Learn

### How subagents are spawned

- **Claude Agent SDK / Claude Code:** the coordinator calls a built-in tool (historically called **Task**, shown as **Agent** in newer versions) with a description of the job and which agent type to use. For the coordinator to delegate, that tool must be in its **allowed tools**.
- **Agent definitions** describe each subagent type: a `description` (when to use it), a `prompt`/system prompt (how to behave) and `tools` (what it may use).
- **Raw Messages API:** a subagent is simply a separate conversation your code starts.

> **Official (Agent SDK):** `ClaudeAgentOptions(agents={...})` takes `AgentDefinition(description=..., prompt=..., tools=[...], model=...)`. Subagents cannot spawn further subagents.

### What context to pass

| Include | Why |
|---|---|
| The overall goal and this subagent's piece | So it can judge relevance |
| Relevant prior findings **with metadata** (source URL, document name, page, date) | So claims stay attributable |
| Quality criteria / definition of done | Focuses effort |
| Output format (fields) | Makes merging reliable |
| Constraints (time period, regions, tools to avoid) | Prevents wasted work |

Prefer **goal + criteria** prompts to rigid step-by-step scripts: subagents adapt better when they understand *what* good looks like.

### Structured hand-offs: separate content from metadata

Bad: "Here is what the search agent found: Revenue grew 12% … (long paragraph)".
Good:
```json
[{"claim": "EU market grew 12% in 2025", "evidence": "Table 3", "source": "https://…/report.pdf",
  "page": 14, "published": "2026-02-10"}]
```
The synthesis subagent can now cite precisely and detect conflicts.

### Parallel vs sequential

| Use parallel when… | Use sequential when… |
|---|---|
| Sub-tasks are independent | Step B needs step A's output |
| You want lower wall-clock time | Order matters for correctness |

In the Agent SDK/Claude Code, parallel spawning = the coordinator emits **several Task/Agent tool calls in a single response**, not one per turn.

### Agent-to-agent communication

In hub-and-spoke designs there is no direct channel between subagents. Subagent A's findings reach subagent B only if the coordinator includes them in B's prompt.

## Real-world example

**Software development agent** fixing a flaky test suite:
1. Coordinator spawns, **in parallel**, three exploration subagents: "find all tests touching `PaymentService`", "list recent changes to `payments/`", "find shared fixtures with timing assumptions". Each returns file paths + line numbers + a one-line finding.
2. **Sequentially**, a fix subagent receives the combined, structured findings and proposes a change.
3. A separate review subagent (no access to the fixer's reasoning) checks the diff.

## Architecture

```
 Coordinator response #1 (one turn, three tool calls → parallel):
   tool_use Agent(type="explorer", prompt="Goal… Known so far: [...] Return: [{file,line,finding}]")
   tool_use Agent(type="explorer", prompt="…")
   tool_use Agent(type="explorer", prompt="…")
             │            │            │        (isolated contexts, run concurrently)
             ▼            ▼            ▼
        results ──▶ coordinator merges ──▶ response #2: Agent(type="fixer", prompt=<merged findings>)
```

## Python code

Using the Claude Agent SDK (requires the Claude Code CLI to be installed; signatures checked against `claude-agent-sdk` 0.2.x):

```python
import asyncio
from claude_agent_sdk import AgentDefinition, ClaudeAgentOptions, query

options = ClaudeAgentOptions(
    model="claude-opus-5-5",
    allowed_tools=["Agent", "Read", "Grep", "Glob"],    # coordinator may delegate + read
    agents={
        "explorer": AgentDefinition(
            description="Use to locate code relevant to a question. Read-only.",
            prompt=("You explore code. Return JSON list of {file, line, finding}. "
                    "Never edit files. Include only evidence you actually read."),
            tools=["Read", "Grep", "Glob"],               # scoped: no Write/Edit/Bash
        ),
    },
)

async def main():
    prompt = ("Find why tests in tests/payments are flaky. Spawn explorer subagents IN PARALLEL for: "
              "(1) tests touching PaymentService, (2) shared fixtures using time.sleep or datetime.now, "
              "(3) recent changes under payments/. Give each the full goal and the expected output format.")
    async for message in query(prompt=prompt, options=options):
        print(type(message).__name__)

asyncio.run(main())
```

Notes: the delegation tool must be allowed (`"Agent"`; older docs and the exam guide call it `Task`); each `AgentDefinition` restricts its tools; the prompt explicitly asks for **parallel** spawning and a **structured** output format.

## Hands-on exercise

1. Take this weak delegation: *"Research competitor pricing."* Rewrite it as a full brief with goal, known facts with sources, criteria, output schema and constraints.
2. In `labs/daily/day03_coordinator.py`, change the subagent output from free text to `{claim, evidence, source, date}` objects and make the synthesis step cite sources.

## Common mistakes

- Assuming subagents inherit the coordinator's conversation or files it already read.
- Passing findings without their sources → the final report cannot be attributed.
- Spawning subagents one per turn when they are independent (slow).
- Forgetting to include the delegation tool in the coordinator's allowed tools.

## Exam tips

- "Subagent produced irrelevant/duplicate work" → it lacked context; pass prior findings explicitly.
- "Final report lacks citations" → hand-offs did not preserve metadata; use structured claim/source formats.
- "Make it faster" with independent work → multiple Task/Agent calls in one coordinator response.

## Summary

Subagents start blank: brief them with the goal, prior findings plus metadata, quality criteria and an output format. Spawn independent subagents in parallel from a single coordinator response; chain dependent ones sequentially. Keep hand-offs structured so content and provenance survive.

**Knowledge check:** Why separate `claim` from `source` in a hand-off? (So later steps can cite, verify and detect conflicts.)
