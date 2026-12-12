---
slug: codebase-context
title: Managing context in large codebase exploration
day: 13
domain: 5
objectives: ["5.4", "3.4"]
subtopics: ["Context degradation in long sessions", "Scratchpad files", "Subagent delegation for exploration", "Phase summaries and /compact", "State manifests for crash recovery", "Context management in multi-agent systems"]
minutes: 30
last_reviewed: 2026-12-12
docs: ["https://code.claude.com/docs/en/best-practices", "https://code.claude.com/docs/en/sub-agents", "https://docs.claude.com/en/docs/agents-and-tools/tool-use/memory-tool"]
---
## Simple explanation

Exploring a huge codebase in one long session is like reading a 1,000-page manual in one sitting while keeping all your notes in your head. After a few hours you start saying "it probably works the usual way" instead of remembering exactly which class does what.

Better: **write notes to a notebook as you go** (scratchpad files), **send assistants to read whole chapters and report back** (subagents), and **summarise each chapter before starting the next** (phase summaries / `/compact`).

## Learn

### Symptom of degradation

In long sessions the model begins referencing "typical patterns" ("this probably uses a repository pattern") instead of the **specific** classes and files it actually read earlier. That's a sign earlier details have been pushed out or diluted.

### Techniques

| Technique | How | Benefit |
|---|---|---|
| **Scratchpad files** | Agent writes findings to `notes/exploration.md` (file:line evidence) and re-reads when needed | Knowledge survives context limits and compaction |
| **Subagent delegation** | "Find all callers of `charge()`" runs in an Explore/read-only subagent that returns a short list | Main context stays high-level |
| **Phase summaries** | End each phase with a structured summary; start the next phase from it | Prevents carrying raw noise forward |
| **/compact** (Claude Code) | Summarise the conversation, optionally with focus instructions | Frees space mid-session |
| **State manifests** | Long multi-agent jobs write a manifest (`state.json`: tasks done, outputs, next steps) | Crash recovery and resumption without redoing work |
| **Coordinator stays high-level** | Coordinator holds plans and summaries; workers hold details | Scales to big repos |

### Memory for agents

On the API, the **memory tool** (`memory_20250818`) lets an agent read/write files in a memory directory you host — the programmatic version of scratchpad notes.

## Real-world example

**Software development agent — legacy monolith (1.2M lines).** Goal: map how invoices flow from creation to payment. Approach: (1) coordinator writes `PLAN.md`; (2) three Explore subagents map `billing/`, `payments/`, `notifications/` and return `{component, file, responsibility, calls}` lists; (3) findings appended to `notes/invoice-flow.md`; (4) `/compact` after each phase with "keep the component map and open questions"; (5) a `state.json` manifest lets the job resume after a crash at phase 3. The final diagram cites exact files — no "typically" guesses.

## Architecture

```
 Coordinator (high-level plan + summaries)
   ├─ Explore subagent: billing/   ─▶ summary ─┐
   ├─ Explore subagent: payments/  ─▶ summary ─┼─▶ notes/invoice-flow.md (scratchpad, file:line)
   └─ Explore subagent: notify/    ─▶ summary ─┘
   phase end ─▶ /compact (focus: component map) ─▶ next phase starts from summary + notes
   state.json manifest ─▶ resume after crash
```

## Python code

A minimal state manifest + scratchpad for a long-running multi-agent job:

```python
import json
from pathlib import Path

STATE = Path("work/state.json")
NOTES = Path("work/notes.md")

def load_state() -> dict:
    return json.loads(STATE.read_text()) if STATE.exists() else {"done": [], "outputs": {}, "phase": 1}

def save_state(state: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=1))
    tmp.replace(STATE)                                   # atomic write: no half-written manifests

def note(text: str) -> None:
    NOTES.parent.mkdir(parents=True, exist_ok=True)
    with NOTES.open("a") as f:
        f.write(text.rstrip() + "\n")

def run(tasks: dict[str, callable]) -> dict:
    state = load_state()
    for name, fn in tasks.items():
        if name in state["done"]:
            continue                                     # resume: skip finished work
        result = fn()                                    # e.g. a subagent exploring one directory
        state["outputs"][name] = result["summary"]
        state["done"].append(name)
        note(f"## {name}\n{result['summary']}\nEvidence: {', '.join(result['evidence'])}")
        save_state(state)                                # checkpoint after every task
    return state
```

## Hands-on exercise

Use `run()` with three fake tasks; raise an exception in the second on the first run, then run again and confirm only the remaining tasks execute. Then write the `/compact` focus instruction you'd use after an exploration phase.

## Common mistakes

- One marathon session for a huge exploration.
- Keeping findings only in the conversation.
- Coordinator reading raw files itself instead of delegating.
- No checkpoints — a crash restarts hours of work.

## Exam tips

- "Agent starts citing generic patterns late in a long session" → context degradation → scratchpad files, subagents, phase summaries, `/compact`.
- "Recover long multi-agent jobs after crashes" → state manifests/checkpoints.
- Explore subagents isolate verbose discovery.

## Summary

Large-codebase work degrades long contexts. Persist findings in scratchpad files, delegate exploration to subagents, summarise between phases (and use `/compact`), keep the coordinator high-level, and checkpoint progress in a state manifest for recovery.

**Knowledge check:** Late in a session the agent says "this likely uses the standard service layer" instead of naming classes. What's happening and one fix? (Context degradation; write findings to a scratchpad / delegate to subagents / compact with focus.)
