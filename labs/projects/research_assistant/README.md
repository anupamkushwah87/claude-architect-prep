# Project 2 — Multi-Agent Research Assistant

## Business problem
An energy-policy team spends days compiling evidence briefs. Their briefs must survive scrutiny: every number needs a
source and a date, conflicting figures must be shown (not quietly averaged), and gaps — including sources the team
cannot access — must be visible. They want a research assistant that does the legwork in parallel and produces a brief
a reviewer can audit claim by claim.

## Requirements
| # | Requirement | Where |
|---|---|---|
| R1 | Decompose the question so sub-questions **together** cover all of it | `Coordinator.plan` (structured `Plan`) |
| R2 | Sub-questions researched in parallel, each with an isolated context and an explicit brief | `Coordinator.delegate`, `run_subagent` |
| R3 | Transient errors handled locally; permission errors reported, never retried | `ToolBox.fetch_document`, gap rule |
| R4 | Sub-questions with no evidence re-delegated once with new search terms | `Coordinator.run` gap check |
| R5 | Every claim traceable: source ID, publisher, date, exact quote, verified in code | `run_subagent` provenance checks |
| R6 | Conflicting values detected and explained with dates, never averaged | `detect_conflicts`, `Synthesis.conflict_notes` |
| R7 | Summary sentences may only cite claims that exist | citation guard in `Coordinator.synthesise` |
| R8 | Report shows coverage gaps and inaccessible sources | `render_report` |

## Architecture
```
                         ┌─────────────── Coordinator ───────────────┐
 question ──► plan (messages.parse → Plan) ──► delegate (ThreadPool) ──► gap check ──► conflicts (code)
                                                 │      │      │          │ re-delegate      │
                                            subagent subagent subagent ◄──┘ (new hints)      ▼
                                            Q1        Q2       Q3                  synthesis (messages.parse → Synthesis)
                                  own messages[], tools: search_documents,                   │ citation guard
                                  fetch_document, report_findings (strict)                    ▼
                                  ToolBox: retry timeouts, record fetched IDs             report.md
```
Subagents never see each other or the coordinator's history: the brief is their whole world. The coordinator never
sees raw documents: only structured claims. That keeps every context small and focused.

## Components
| File | Purpose |
|---|---|
| `corpus.py` | Fictional library (7 docs): agency report, industry estimate, newspaper repeating old data, survey, paywalled analyst report (permission error), press release, peer-reviewed study (times out once) |
| `research.py` | Pydantic models, tools, `ToolBox`, `run_subagent`, `Coordinator`, `detect_conflicts`, `render_report`, offline `scripted` model |
| `report.md` | Output of the last run |
| `test_research.py` | 11 tests |

## Installation
```bash
pip install -r ../../requirements.txt
```

## Configuration
- Online credentials: `ant auth login` (or `ANTHROPIC_API_KEY`). `LAB_MODEL` overrides the model.
- Subagents run with `output_config={"effort": "low"}` (focused retrieval work); planning and synthesis use the default.
- `SUBAGENT_MAX_TURNS` caps each subagent's loop.

## Running
```bash
python research.py --offline       # deterministic run; writes report.md
python research.py                 # real Claude over the same corpus
```

## Sample input and output
```
coordinator: plan: ['What share of Norland households have a smart meter?', 'What stops ...', 'Do smart meters save ...']
coordinator: gap: Q3 had no evidence -> re-delegating with hints ['bill reduction', 'energy cost', 'consumption']
coordinator: dropped unknown citations ['C99'] from: Analysts forecast 70% adoption by 2028.
[Q1] partial: ... fetch_document({"doc_id": "S5"}) -> permission
[Q3] ok: ... timeout on S7, attempt 1 -> retrying / fetch_document({"doc_id": "S7"}) -> ok
7 claims, 2 conflicts -> report.md
```
`report.md` (excerpt):
```
### adoption_rate
- C1: **42% of households** (as of 2024-12-31) — Norland Energy Agency, government report, published 2025-03-14
- C2: **51% of households** (as of 2025-12-31) — GridTech Association (industry body), industry report, published 2026-06-30
- C3: **42% of households** (as of 2024-12-31) — Norland Daily (newspaper), news, published 2026-08-02
```
Notice C3: a 2026 article repeating 2024 data. Publication date ≠ data date — that is why claims carry `as_of`.

The offline synthesis model deliberately cites a non-existent claim (C99) so you can see the guard remove it.

## Testing
```bash
python -m pytest -q      # 11 passed
```

## Troubleshooting
| Symptom | Cause / fix |
|---|---|
| A subagent "finds" facts it never fetched | Rejected by the `fetched` check and listed under Coverage — tighten the brief |
| `quote_verified` is NO | The model paraphrased. Ask for exact quotes; keep the claim but flag it for review |
| Report averages two numbers | Conflicts are detected in code from `metric`; check subagents use consistent metric names |
| Coordinator keeps retrying a paywalled source | Permission errors must not trigger re-delegation (see gap rule) |
| Plan misses part of the question | Ask for sub-questions that *together* cover the question; compare against required aspects (day 3 lab) |

## Exam objectives covered
1.2 coordinator/subagent design · 1.3 explicit context passing · 1.6 decomposition & gap filling ·
5.3 error propagation · 5.6 provenance and conflicting sources
