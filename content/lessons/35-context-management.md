---
slug: context-management
title: Context windows, accumulation, compaction and summarisation
day: 13
domain: 5
objectives: ["5.1"]
subtopics: ["What is context?", "Context windows and token limits", "Context accumulation", "Context compaction", "Summarisation strategies", "Preserving important information", "Lost in the middle", "Long-running agent workflows"]
minutes: 40
last_reviewed: 2026-12-12
docs: ["https://docs.claude.com/en/docs/build-with-claude/context-windows", "https://docs.claude.com/en/docs/build-with-claude/compaction", "https://docs.claude.com/en/docs/build-with-claude/context-editing"]
---
## Simple explanation

**Context** is everything Claude can "see" for one request: system prompt, tool definitions, the conversation, tool results, documents. The **context window** is the size of the desk: only so many pages fit. As a conversation goes on, pages pile up. When the desk is full you must **file some pages away** — and if you summarise "the customer mentioned a refund amount" instead of keeping "$127.40 on 3 March, order 5521", the important detail is gone.

## Learn

### Tokens and limits

Context is measured in **tokens** (~¾ of an English word). Current Claude models have large windows (up to 1M tokens on recent models), but large ≠ free: cost and latency grow with input, and attention to details in a huge context is not uniform.

### How context accumulates in agents

Each loop adds an assistant turn and tool results. A 40-step investigation with verbose tool output can reach hundreds of thousands of tokens.

### Strategies

| Strategy | What it does | Watch out |
|---|---|---|
| **Trim tool output** at the source | Return only relevant fields | Do it in code, early |
| **Case-facts block** | Keep exact critical facts (IDs, amounts, dates, promises) in a persistent structured block re-sent every turn | Update it when facts change |
| **Summarisation / progressive summarisation** | Replace old turns with a summary | Loses numbers, dates, expectations unless extracted first |
| **Compaction** | Server-side (`compact` beta on the API) or `/compact` in Claude Code summarises earlier context automatically/on demand | Preserve the returned compaction blocks; save critical facts separately |
| **Context editing** | Clear old tool results (`clear_tool_uses`) the agent no longer needs | Don't clear results still referenced |
| **Subagents** | Verbose work happens in a separate context; only summaries return | Pass context explicitly |
| **Ordering** | Put key findings/summaries at the **start**; use clear section headers | "Lost in the middle" effect |

### Lost in the middle

Models tend to use information at the beginning and end of long inputs more reliably than information buried in the middle. When aggregating many findings: lead with a summary of key facts, then the detail with headers.

> **Instructor note:** On the exam, "the agent forgot the refund amount the customer gave 30 turns ago after summarisation" → keep a structured case-facts block outside the summarised history.

## Real-world example

**Customer support conversation (long).** A customer spends 45 minutes with an agent about three orders. Progressive summarisation kept the conversation small but turned "customer was promised a $15 credit by Maria on 2 Dec" into "customer discussed credits". At handoff, the human agent didn't honour the promise. Fix: a `case_facts` JSON (customer ID, orders, amounts, dates, promises made, current status) maintained by code from tool results and sent at the top of every request; summarisation only applies to the chit-chat.

## Architecture

```
 every request:
 ┌───────────────────────────────────────────────────────────────────┐
 │ system prompt                                                     │
 │ CASE FACTS (structured, exact, always first) ← updated by code    │
 │ summary of older turns (lossy, OK for narrative)                  │
 │ recent turns verbatim                                             │
 │ trimmed tool results                                              │
 └───────────────────────────────────────────────────────────────────┘
 big exploration ─▶ subagent context ─▶ short structured summary back
```

## Python code

```python
import json
import anthropic

client = anthropic.Anthropic()

class Conversation:
    def __init__(self, system: str, keep_recent: int = 12):
        self.system, self.keep_recent = system, keep_recent
        self.case_facts: dict = {"customer_id": None, "orders": {}, "promises": [], "status": "open"}
        self.summary = ""
        self.turns: list[dict] = []

    def record_fact(self, key: str, value) -> None:              # called by YOUR code from tool results
        self.case_facts[key] = value

    def _compact(self) -> None:
        if len(self.turns) <= self.keep_recent:
            return
        old, self.turns = self.turns[:-self.keep_recent], self.turns[-self.keep_recent:]
        while self.turns and self.turns[0]["role"] != "user":   # history must start with a user turn
            old.append(self.turns.pop(0))
        text = json.dumps(old, default=str)[:200_000]
        r = client.messages.create(model="claude-opus-5-5", max_tokens=2000,
            system="Summarise the conversation narrative. Exact numbers live in CASE FACTS; don't restate them.",
            messages=[{"role": "user", "content": f"Previous summary: {self.summary}\nNew turns: {text}"}])
        self.summary = "".join(b.text for b in r.content if b.type == "text")

    def ask(self, user_text: str) -> str:
        self.turns.append({"role": "user", "content": user_text})
        self._compact()
        system = (f"{self.system}\n\n<case_facts>\n{json.dumps(self.case_facts, indent=1)}\n</case_facts>\n"
                  f"<earlier_summary>\n{self.summary}\n</earlier_summary>")
        r = client.messages.create(model="claude-opus-5-5", max_tokens=4000, system=system, messages=self.turns)
        self.turns.append({"role": "assistant", "content": r.content})
        return "".join(b.text for b in r.content if b.type == "text")
```

(Placing case facts in the system prompt changes the prompt each turn; for heavy caching you might instead append them as the latest user-side block. The principle — exact facts kept outside lossy summaries — is what matters.)

## Hands-on exercise

`python labs/daily/day13_context.py --offline` simulates a 40-turn conversation. Run it with summarisation only, then with the case-facts block, and compare whether the final handoff contains the promised credit amount and date.

## Common mistakes

- Summarising away exact numbers, dates and commitments.
- Dumping full API payloads into history.
- Putting the most important information in the middle of a huge prompt.
- Assuming a bigger context window removes the need for context design.

## Exam tips

- Lost details after summarisation → persistent structured facts block.
- Context filling with verbose tool output → trim to relevant fields; subagents for exploration.
- Long aggregated inputs → key findings first, section headers.

## Summary

Context is finite and attention within it is uneven. Trim tool output, keep exact critical facts in a persistent structured block, summarise only narrative, compact or clear old tool results when needed, delegate verbose work to subagents, and put key information first.

**Knowledge check:** After summarisation the agent no longer knows the refund amount. Best fix? (Keep a case-facts block with exact values outside the summarised history.)
