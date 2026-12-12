# Project 1 — Customer Support Resolution Agent

## Business problem
Kettle & Co's support team spends most of its time on routine refunds. Leadership wants an agent that resolves
routine refunds end to end, but **never** refunds an unverified person, never exceeds the $500 approval limit, and hands
anything else to a human with a summary good enough that the human never has to re-ask the customer.

## Requirements
| # | Requirement | Where it is enforced |
|---|---|---|
| R1 | Identity verified before any account read/write | `tools.pre_tool` (code gate, not prompt) |
| R2 | Refunds > $500 are never executed by the agent | `tools.pre_tool` policy hook → `policy` error |
| R3 | Refund ≤ remaining refundable amount | `tools.execute` → `validation` error |
| R4 | Model always sees one date/status format | `tools.post_tool` normaliser |
| R5 | Errors tell the model what to do next | structured `{error, message, retryable}` |
| R6 | Escalations are self-contained | `escalate_to_human` schema (all fields required) |
| R7 | Key facts survive history trimming | `SupportAgent.facts` rendered into the system prompt |
| R8 | The loop cannot run forever | `MAX_ITERATIONS` safety net → automatic escalation |

## Architecture
```
 customer ─► SupportAgent.send()
              │  history (trimmed to last 2 exchanges) + system [SYSTEM (cached) | CASE FACTS]
              ▼
        messages.create(tools=TOOLS) ──► stop_reason?
              │ tool_use                         │ end_turn / max_tokens / refusal
              ▼                                  ▼
   for each tool_use block:                  reply to customer
     pre_tool (gate, policy) ─ blocked ─► is_error result
     execute  (backend)
     post_tool (normalise)
     update CASE FACTS
   all tool_results ─► ONE user message ─► loop
```

## Components
| File | Purpose |
|---|---|
| `tools.py` | Tool schemas, demo backend, `Session` state, `pre_tool` / `post_tool` hooks, `run_tool` |
| `agent.py` | `SupportAgent` (manual loop, case facts, trimming, iteration cap) and the offline `scripted_model` |
| `test_agent.py` | 12 tests: gate, split-refund bypass, policy, validation, normaliser, isolation, loop paths, one-message tool results, cap, caching layout |

## Installation
```bash
pip install -r ../../requirements.txt
```

## Configuration
- Credentials for online runs: `ant auth login` (or `ANTHROPIC_API_KEY` in your shell / a secrets manager — never in code).
- `LAB_MODEL` overrides the model (default `claude-opus-5-5`). `REFUND_LIMIT` lives in `tools.py`.
- `KEEP_EXCHANGES` and `MAX_ITERATIONS` in `agent.py`.

## Running
```bash
python agent.py --offline                 # scripted 4-turn conversation, no network
python agent.py                           # same conversation with real Claude
python agent.py "Refund O-1001 please, I'm ana@example.com, it arrived cracked"
```

## Sample input and output
```
Customer: Hi, my kettle O-1001 arrived cracked. I want a refund. Email: ana@example.com
  tool: lookup_order({"order_id": "O-1001"}) -> ERROR {"error": "prerequisite", ...}
  tool: verify_customer({"email": "ana@example.com", "order_id": "O-1001"}) -> {"verified": true, ...}
  tool: lookup_order(...) -> {... "status": "delivered", "delivered_at": "2026-12-01T00:00:00+00:00" ...}
  tool: process_refund({"order_id": "O-1001", "amount_usd": 89.99, "reason": "damaged"}) -> {"refund_id": "R-0001", ...}
Agent: Done: refund R-0001 for $89.99 on O-1001 has been processed. ...

Customer: ... order O-1002 ... Refund that too please.
  tool: process_refund({... "amount_usd": 749.0 ...}) -> ERROR {"error": "policy", ...}
  tool: escalate_to_human({... "reason": "policy_limit", "amount_usd": 749.0 ...}) -> {"ticket_id": "H-0001", ...}
Agent: This refund is above what I can approve, so I've passed it to a colleague (ticket H-0001) ...

Customer: Sorry, what was the status of my refund for the kettle again?
Agent: Yes, refund R-0001 for $89.99 on O-1001 was processed.      <- turn 1 was trimmed; answered from CASE FACTS
```
The offline model is scripted to try `lookup_order` *before* verifying, so you can watch the gate work. Real Claude
usually verifies first because the system prompt says so — the gate is what makes it **guaranteed**.

## Testing
```bash
python -m pytest -q        # 12 passed
```

## Troubleshooting
| Symptom | Cause / fix |
|---|---|
| 400 "tool_use ids were found without tool_result blocks" | A trim cut between a tool_use and its result. `_trim` only cuts at plain user messages — keep it that way |
| 400 about thinking blocks | You modified or dropped `resp.content` before appending. Append it unchanged |
| Agent tries $749 as two $374.50 refunds | Blocked: the policy check is cumulative per order. Prompt-only rules would miss this |
| Escalation summary says "see above" | The human can't see the chat. The schema forces explicit fields; tighten descriptions if needed |
| `tool_choice` `{"type":"any"}` returns 400 | Forced tool choice is rejected on current Opus/Sonnet models; use `auto` and the prompt |

## Exam objectives covered
1.1 agentic loop & stop_reason · 1.4 programmatic enforcement, structured handoff · 1.5 pre/post tool hooks ·
2.1 tool descriptions · 2.2 structured errors · 5.1 case facts & trimming · 5.2 escalation criteria
