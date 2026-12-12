# Project 6 — Enterprise Knowledge Assistant

## Business problem
Employees ask HR, Finance and IT the same policy questions every day. A chatbot that answers from memory is worse than
none: it confidently quotes last year's hotel limit or a team wiki's "rule of thumb". The company wants an assistant
that answers **only** from current policy documents, shows exactly where each answer comes from, points out when
documents disagree, asks when a question is ambiguous, and routes anything it cannot answer to the right owner.

## Requirements
| # | Requirement | Where |
|---|---|---|
| R1 | Answer only from retrieved documents; say so when they don't cover it | system prompt criteria 1–3 + `not_in_sources` |
| R2 | Every answer cites chunk ID + exact quote; citations verified in code | `KnowledgeAssistant.ask` citation check |
| R3 | Current policy beats superseded versions and unofficial wikis; disagreements reported | chunk metadata + `conflicts` |
| R4 | Context stays within a budget; the most authoritative, most relevant chunks go in first | `kb.pack_context` |
| R5 | Ambiguous questions get one clarifying question | `needs_clarification` |
| R6 | Escalate: explicit human request, no relevant documents, sources don't answer, unverifiable answer, truncated output | `_escalate` paths |
| R7 | Consistent output format | few-shot examples + `messages.parse(output_format=Answer)` |

## Architecture
```
 question ─► human request? ── yes ─► ticket (no model call)
     │ no
     ▼
 BM25 retrieve (kb.Retriever) ── no hits ─► ticket to default owner (no model call)
     │
     ▼
 pack_context: drop weak matches → order current > unofficial > superseded → fit token budget (notes what was left out)
     │
     ▼
 messages.parse(system = criteria + few-shot [cached], user = <chunk id status version effective owner> … QUESTION)
     │ Answer {status, answer, citations[], conflicts[], clarifying_question}
     ▼
 verify citations (chunk in context AND quote in chunk text)
     ├─ answered + ≥1 verified citation ─► answer with sources and conflicts
     ├─ needs_clarification ───────────► ask
     └─ not_in_sources / no verified citation / bad stop_reason ─► ticket routed to the document owner
```

## Components
| File | Purpose |
|---|---|
| `docs/*.md` | 6 sample documents with front matter (`status: current / superseded / unofficial`, version, effective date, owner) |
| `kb.py` | Loading, heading-level chunking, BM25 retrieval, `pack_context`, `render_context` |
| `assistant.py` | `Answer` schema, prompt (criteria + few-shot), `KnowledgeAssistant`, offline `scripted` model, CLI |
| `test_assistant.py` | 13 tests |

## Installation
```bash
pip install -r ../../requirements.txt
```

## Configuration
- Online credentials: `ant auth login` (or `ANTHROPIC_API_KEY`). `LAB_MODEL` overrides the model.
- `CONTEXT_BUDGET_TOKENS` (assistant.py) is deliberately tiny (120) so you can watch chunks being left out; real
  deployments use thousands. Use `client.messages.count_tokens` instead of the length/4 estimate for exact budgets.
- Add documents by dropping Markdown files with the same front matter into `docs/`.

## Running
```bash
python assistant.py --offline                                   # the 7 sample questions
python assistant.py "What is the hotel limit in Tokyo?"          # real Claude
```

## Sample input and output
```
Q: What is the hotel limit per night?
[answered] Hotel stays are reimbursed up to $250 per night including taxes.
  source: travel-policy-v3#hotels — Travel and Expenses Policy v3 (current, effective 2026-01-01)
  CONFLICT: expenses-faq#how-much-can-i-spend-on-a-hotel (unofficial, effective 2025-02-10) says: "Our rule of thumb
            is $225 per night ..." — differs from travel-policy-v3#hotels (current, effective 2026-01-01). The current document applies.
  context: left out travel-policy-v3#meals (weak match); ...; left out travel-policy-v2#hotels (budget)

Q: How much leave do I get?
[needs_clarification] Do you mean annual leave, parental leave or sick leave?

Q: Is there a mileage rate for using my own car for business travel?
[escalated] The provided documents do not cover this. I've asked the document owner (Finance (finance-policy@example.com), KB-001).
```

## Testing
```bash
python -m pytest -q      # 13 passed
```
Includes a "fabricating" model that invents a $400 limit with a quote that is not in the document — the citation
check rejects it and the question is escalated instead of answered.

## Troubleshooting
| Symptom | Cause / fix |
|---|---|
| Answers quote an old version | Check front matter `status`; superseded chunks are ranked last and labelled |
| Everything escalates with "no verifiable citation" | The model paraphrases quotes. Strengthen "copy the exact words"; check quote normalisation |
| Relevant chunk missing | It was a "weak match" or over budget — see the `context:` notes; raise the budget or improve chunking |
| `cache_read_input_tokens` stays 0 | The system prompt is below the model's minimum cacheable length, or something volatile was added to it |
| Wrong owner gets tickets | Routing uses the top retrieved chunk's `owner`; give every document an owner |

## Exam objectives covered
5.1 context budget and selection · 5.2 escalation and clarification · 5.6 provenance, versions and conflicts ·
4.1 explicit criteria · 4.2 few-shot examples
