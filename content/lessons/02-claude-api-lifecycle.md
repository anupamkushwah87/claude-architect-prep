---
slug: claude-api-lifecycle
title: The Claude API request and response lifecycle
day: 1
domain: 1
objectives: ["1.1"]
subtopics: ["Claude API request and response lifecycle", "Messages, roles and content blocks", "stop_reason values", "Statelessness and history"]
minutes: 30
last_reviewed: 2026-12-12
docs: ["https://docs.claude.com/en/api/messages", "https://docs.claude.com/en/docs/build-with-claude/working-with-messages"]
---
## Simple explanation

Think of the Claude API as a **letter service with no memory**. Each time you write, you must include the *whole* conversation so far, because the person replying does not keep copies. You put the letter in an envelope (the **request**), they send back a reply (the **response**), and on the reply is a sticky note saying *why they stopped writing*: "I'm finished", "I need you to look something up for me", or "I ran out of paper". That sticky note is **stop_reason**.

## Learn

### Why the API is stateless

Statelessness makes the service simple to scale and gives **you** full control over what the model sees. The price: your application must store and resend history, and must decide what to keep when the history gets long (Domain 5).

### Anatomy of a request

| Field | Meaning | Beginner analogy |
|---|---|---|
| `model` | Which Claude model answers | Which expert you write to |
| `max_tokens` | Maximum length of the reply in tokens (≈ ¾ of a word each) | How much paper you give them |
| `system` | Standing instructions: role, rules, format | The job description pinned above the desk |
| `messages` | Alternating `user` / `assistant` turns | The letters exchanged so far |
| `tools` | Tool definitions Claude may request | The phone extension list |

### Anatomy of a response

- `content`: a **list of blocks**. Types you will meet: `text`, `tool_use`, `thinking`.
- `stop_reason`: why generation ended.
- `usage`: input and output token counts (what you pay for).

### stop_reason values you must know

| Value | Meaning | What your code should do |
|---|---|---|
| `end_turn` | Claude finished its answer | Show the answer / end the loop |
| `tool_use` | Claude wants one or more tools run | Run them, send `tool_result` blocks, call again |
| `max_tokens` | Reply was cut off at your limit | Raise `max_tokens` or ask Claude to continue; never treat as complete |
| `stop_sequence` | A custom stop string you configured was produced | Handle per your design |
| `pause_turn` | A long server-side tool turn was paused | Send the paused turn back to continue |
| `refusal` | Claude declined for safety reasons | Do not read the content as an answer; handle gracefully |

> **Official:** Responses are lists of content blocks; check each block's `type` before reading `.text`.

> **Version note (2026):** Current models such as Claude Opus 5.5 always use adaptive thinking and do not accept assistant "prefill" turns; control format with system instructions or structured outputs instead. The exam focuses on concepts (stop_reason, history, tools) that are stable across versions.

### Lifecycle step by step

1. Build `messages` (all prior turns + the new user turn).
2. Send the request.
3. Inspect `stop_reason`.
4. Append the assistant's **entire** `content` to `messages` if the conversation continues.
5. Next user turn (or tool results) → go to 2.

## Real-world example

**Customer support chat.** The customer writes three messages over five minutes. Your backend stores each turn in a database. For message three it sends: system prompt + user msg 1 + assistant reply 1 + user msg 2 + assistant reply 2 + user msg 3. If you forgot to send reply 1, Claude would not know it had already promised a callback — and might contradict itself. The "memory" users perceive is entirely the history *you* resend.

## Architecture

```
 Your app                                   Claude API
 ┌──────────────────────────┐   request    ┌──────────────────────┐
 │ history (DB / list)      │─────────────▶│ model reads:          │
 │  system + messages + tools│              │  system, messages,    │
 │                          │◀─────────────│  tools → generates    │
 │ append response.content  │   response    │ content blocks +      │
 │ inspect stop_reason      │  (stateless)  │ stop_reason + usage   │
 └──────────────────────────┘              └──────────────────────┘
```

## Python code

```python
import anthropic

client = anthropic.Anthropic()
history = []                                            # 1. YOU own the conversation

def ask(user_text: str) -> str:
    history.append({"role": "user", "content": user_text})          # 2. add the new user turn
    resp = client.messages.create(
        model="claude-opus-5-5",
        max_tokens=2048,
        system="You are a concise support assistant for Acme Telecom.",
        messages=history,                                            # 3. send the WHOLE history
    )
    if resp.stop_reason == "max_tokens":                             # 4. truncated -> not complete
        print("warning: answer was cut off; consider a higher max_tokens")
    history.append({"role": "assistant", "content": resp.content})   # 5. keep ALL blocks, not just text
    print("tokens in/out:", resp.usage.input_tokens, resp.usage.output_tokens)
    return "".join(b.text for b in resp.content if b.type == "text")

print(ask("My internet is down. My account is 4471."))
print(ask("What account number did I give you?"))    # works only because history was resent
```

Key lines: (1) history is a plain Python list you control; (3) every call resends it; (4) `max_tokens` means "cut off", not "done"; (5) append the full `resp.content` (it may contain tool_use or thinking blocks that later requests need), not just the text string.

## Hands-on exercise

1. Run `python labs/daily/day01_first_call.py --offline`, then (with credentials) without `--offline`.
2. Modify `ask()` so it does **not** append the assistant reply. Ask the follow-up question. Observe the model losing context.
3. Set `max_tokens=20` and ask for a long explanation. Print `stop_reason`. What does your code need to do differently?

## Common mistakes

- **Appending only the text** of a response instead of the whole `content` list — tool_use/thinking blocks are lost and later tool results cannot be matched.
- **Treating `max_tokens` as success.** The answer is incomplete.
- **Reading `content[0].text` blindly.** The first block may be a `thinking` or `tool_use` block.
- **Putting volatile data (timestamps) at the top of the system prompt**, which also hurts prompt caching.

## Exam tips

- "The model forgot what the user said earlier" → the application did not resend history (or a summary dropped it).
- If a question asks how the application knows Claude wants a tool, the answer is `stop_reason == "tool_use"` and the `tool_use` content blocks — not parsing the assistant's text.
- Know that `end_turn` is the normal completion signal.

## Summary

Every Messages API call is stateless: your app sends system instructions, the full message history and tool definitions; Claude returns content blocks, a `stop_reason` and token usage. `stop_reason` drives what your code does next. Append the complete response content to history to keep the conversation coherent.

**Knowledge check:** A reply ends with `stop_reason = "max_tokens"`. Is the task complete? (No — the output was truncated.)
