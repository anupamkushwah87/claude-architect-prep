# Project 5 — Invoice and Document Extraction Agent

## Business problem
Accounts payable keys ~3,000 supplier invoices a month by hand. Errors in totals or PO numbers cause
duplicate or blocked payments. The team wants automatic extraction **without** silently booking wrong numbers,
and evidence before reducing human review.

## Requirements
- Output must always match a fixed schema (no parsing failures downstream).
- Absent values are `null`, never invented (e.g. a missing PO number).
- Business rules validated in code: line maths, totals, currency.
- Validation failures are retried **with the specific error**, at most twice, then routed to a human.
- Inconsistent source documents are flagged (`conflict_detected`), not "fixed" by the model.
- Low-confidence critical fields go to human review; thresholds justified by a labelled, stratified sample.
- Nightly bulk runs use the Message Batches API.

## Architecture
```
 invoice text ──▶ messages.parse(output_format=Invoice)  (schema-guaranteed JSON)
                        │
                        ▼
                business_errors()  ── errors? ──▶ retry with exact errors (≤2) ──▶ still failing ▶ human review
                        │ ok
                        ▼
                    route(): conflict or non-high critical confidence ──▶ human review
                        │
                        ▼
                  straight-through ──▶ ERP          (random audit sample ──▶ labelled.jsonl ──▶ evaluate.py)
 nightly: batch.py builds the same requests for the Message Batches API (custom_id per document)
```

## Components
| File | Purpose |
|---|---|
| `extract.py` | Pydantic schema, `extract_with_retry`, `business_errors`, `route`, offline script |
| `batch.py` | Build / submit / collect a Message Batches job; validates each result |
| `evaluate.py` | Accuracy by document type and field; calibration of confidence (lesson 38) |
| `labelled.jsonl` | **Synthetic** labelled sample for the evaluation exercise |
| `samples/` | Four invoices: clean, missing PO, misread quantity, inconsistent printed total |
| `test_extract.py` | Offline tests of the whole control flow |

## Installation
```bash
pip install -r ../../requirements.txt
```

## Configuration
- Credentials for online runs: `ant auth login` (or set `ANTHROPIC_API_KEY`). Never put keys in code.
- Model: `LAB_MODEL` env var (default `claude-opus-5-5`). Effort is set to `low` — extraction is a simple, high-volume task; raise it if your measurements show a gain.

## Running
```bash
python extract.py samples/invoice_002.txt --offline
python extract.py --offline                 # all samples
python extract.py samples/invoice_003.txt   # real model
python batch.py --dry-run
python evaluate.py
```

## Sample input and output
Input `samples/invoice_004.txt` (printed total 1,250.00, lines sum to 1,205.00). Offline output:
```
attempt 1 failed validation: ['sum(line_total)=1205.0 != stated_total=1250.0']
{"status": "ok", "route": "human_review", "attempts": 2}
... "stated_total": 1250.0, "conflict_detected": true, "conflict_note": "Printed total 1,250.00 but line items sum to 1,205.00"
```

## Testing
```bash
python -m pytest -q      # 9 offline tests: null PO, retry feedback, bounded retries, conflict routing, batch ids, segment accuracy
```
Offline tests check control flow with scripted replies. To judge extraction quality, run online against your own labelled documents.

## Troubleshooting
| Symptom | Fix |
|---|---|
| `stop_reason=max_tokens` result | Raise `max_tokens`; very long invoices may need chunking |
| `stop_reason=refusal` | Routed to human review automatically; inspect the document |
| Same validation error after retries | Probably a source inconsistency or missing data — it should go to review, not loop |
| Batch item `errored` | Fix the request (e.g. oversize document) and resubmit only that `custom_id` |
| 400 about schema | Keep schemas simple: closed objects, all fields required, nullable for optional values |

## Exam objectives covered
4.3 structured output · 4.4 validation and retry · 4.5 batch processing · 5.5 human review and calibration
