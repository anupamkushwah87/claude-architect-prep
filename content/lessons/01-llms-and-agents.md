---
slug: llms-and-agents
title: What are LLMs and AI agents?
day: 1
domain: 1
objectives: ["1.1", "1.6"]
subtopics: ["What are LLMs and AI agents?", "Agentic systems versus traditional workflows", "When NOT to build an agent"]
minutes: 30
last_reviewed: 2026-12-12
docs: ["https://www.anthropic.com/engineering/building-effective-agents", "https://docs.claude.com/en/docs/intro"]
---
## Simple explanation

Imagine a very well-read assistant who has read millions of books, manuals and code files. You hand them a note, they read it, and they write a reply. They cannot walk around the office, open a database or send an e-mail. They can only **read text and write text**. That is a **large language model (LLM)**. Claude is an LLM.

Now give that assistant a phone and a list of extensions they are allowed to call: "Order system: ext. 101", "Refund desk: ext. 102". The assistant can now decide *on their own* to call ext. 101, listen to the answer, think, call ext. 102, and finally write back to you. An assistant that can **choose actions, see the results and decide what to do next until the job is done** is an **AI agent**.

So:

- **LLM** = the brain that reads and writes text.
- **Tool** = a capability you give the brain (look up an order, run a test, search the web).
- **Agent** = the brain + tools + a loop that lets the brain keep going until the task is finished.

## Learn

### Why agents exist

Many real tasks cannot be done in one reply. "Refund order 8812 if it qualifies" needs at least three steps: find the customer, check the order, issue the refund. A plain LLM call would have to *guess* the order status. An agent can *look it up*.

### Three levels of LLM application

| Level | Who decides the steps? | Example | When to use |
|---|---|---|---|
| Single call | Nobody — one request, one answer | Classify an e-mail as "billing" or "technical" | The task fits in one prompt |
| Workflow (fixed pipeline) | **Your code** decides the order of steps | Extract invoice → validate → store | Steps are known in advance |
| Agent | **The model** decides the next step at run time | Support agent that investigates whatever the customer asks | Steps cannot be fully predicted |

> **Official:** Anthropic's guidance ("Building effective agents") recommends starting with the simplest solution and adding agentic complexity only when it clearly improves results.

> **Instructor note:** On the exam, an answer that adds a multi-agent system where a single call or fixed workflow would do is usually a distractor. "More advanced" is not "more correct".

### How an agent works internally (preview of Day 2)

1. Your code sends Claude the conversation plus a list of **tool definitions** (name, description, JSON input schema).
2. Claude either answers, or replies with a **tool_use** request ("call `lookup_order` with `{"order_id": "8812"}`") and stops with `stop_reason = "tool_use"`.
3. **Your code** runs the tool (Claude never executes anything itself) and sends the result back as a **tool_result**.
4. Repeat until Claude replies with `stop_reason = "end_turn"`.

That repeat-until-done cycle is the **agentic loop**. The model chooses *which* tool and *when*; your code is the hands.

### Agentic system vs traditional workflow

| Question | Traditional workflow | Agentic system |
|---|---|---|
| Control flow | Hard-coded `if/else` | Model-driven tool selection |
| Handles unexpected input | Poorly — needs a new branch | Well — model adapts |
| Predictability / auditability | High | Lower → needs guardrails (hooks, gates, validation) |
| Cost and latency | Low, fixed | Higher, variable |

## Real-world example

**Insurance claims intake.** An insurer receives 4,000 claim e-mails a day.

- *Single call:* "Classify this e-mail: new claim, claim update, complaint, other." Perfect for an LLM call — fast, cheap, no tools needed.
- *Workflow:* For new claims, the code always runs: extract policy number → look up policy → check coverage dates → create a case. The steps never change, so the **code** controls the order and Claude only does extraction.
- *Agent:* For complaints, the investigation differs every time: sometimes the payment system, sometimes the adjuster notes, sometimes a previous claim. Here an agent with tools `get_claim`, `get_payments`, `get_adjuster_notes` and `escalate_to_human` lets Claude pick the path.

The architect's job is to choose the **right level per sub-task**, not one level for the whole company.

## Architecture

```
            Single call                Workflow (code-driven)             Agent (model-driven)
  ┌──────┐   ┌────────┐       ┌──────┐  ┌──────┐  ┌──────┐        ┌────────────────────────────┐
  │ Text │──▶│ Claude │──▶ out │Step 1│─▶│Step 2│─▶│Step 3│        │  ┌────────┐   tool_use     │
  └──────┘   └────────┘       └──────┘  └──────┘  └──────┘        │  │ Claude │──────────────┐ │
                              (each step may call Claude)          │  └────────┘◀─tool_result─┐│ │
                                                                   │      │ end_turn      ┌──┴▼─┴─┐
                                                                   │      ▼               │ Your  │
                                                                   │   Final answer       │ code  │
                                                                   └──────────────────────┴runs──┘
                                                                                          tools
```

## Python code

A single call — the simplest building block. Every agent is built from repeated calls like this one.

```python
import anthropic                      # 1. Official Anthropic SDK (pip install anthropic)

client = anthropic.Anthropic()        # 2. Reads ANTHROPIC_API_KEY or an `ant auth login` profile

response = client.messages.create(    # 3. One request to the Messages API
    model="claude-opus-5-5",          # 4. Which Claude model to use
    max_tokens=1024,                  # 5. Upper limit on the length of the reply
    system="You classify insurance e-mails. Reply with one word: new_claim, claim_update, complaint or other.",
    messages=[                        # 6. The conversation so far (here: one user turn)
        {"role": "user", "content": "Hi, I want to report water damage in my kitchen from last night."}
    ],
)

for block in response.content:       # 7. The reply is a LIST of content blocks
    if block.type == "text":         # 8. Here we only expect text
        print(block.text)            #    -> new_claim
print(response.stop_reason)           # 9. Why Claude stopped -> "end_turn"
```

Line by line: (1) import the SDK; (2) create a client — it finds credentials itself, so no key appears in code; (3)–(6) send the model name, a length limit, a **system prompt** (standing instructions) and the **messages** list; (7)–(8) the answer arrives as blocks because a reply can mix text, tool requests and other block types; (9) `stop_reason` explains why generation ended — the key field for agents.

## Hands-on exercise

1. Run `python labs/daily/day01_first_call.py --offline` and read the printed response object.
2. Write down three tasks from your own job. For each, decide: single call, workflow, or agent? Justify each answer in one sentence using the table in **Learn**.
3. For the task you marked "agent", list the tools it would need (name + one-line purpose). Keep it to five tools or fewer.

Success check: at least one of your three tasks should *not* need an agent. If all three became agents, re-read the "When to use" column.

## Common mistakes

- **Thinking Claude executes tools.** Claude only *requests* a tool call. Your code runs it and returns the result.
- **Building an agent for a fixed process.** If the steps never change, a workflow is cheaper, faster and easier to audit.
- **Believing the model remembers previous requests.** Each API call is independent; your code must resend the history (Day 2).
- **Assuming "agent" means "multi-agent".** Most problems need one agent or none.

## Exam tips

- When a scenario says the process is **predictable** or **must always follow the same steps**, prefer a code-driven workflow or programmatic enforcement over "let the agent decide".
- When the scenario is **open-ended** ("investigate", "research", "whatever the customer asks"), model-driven tool selection is appropriate.
- Distractors often say "add more agents" or "use a bigger prompt". Ask: what is the *simplest* design that meets the stated requirement?

## Summary

An LLM reads and writes text. A tool is a capability your code exposes. An agent is an LLM in a loop that chooses tools until the task is done. Choose the simplest level — single call, workflow, or agent — that meets the requirement, and remember that your code, not Claude, executes tools.

**Knowledge check:** In the claims example, why is the "new claim" path a workflow rather than an agent? (Answer: the steps are always the same, so code can control them deterministically.)
