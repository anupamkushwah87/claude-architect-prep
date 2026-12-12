---
slug: human-review
title: Human review workflows and confidence calibration
day: 13
domain: 5
objectives: ["5.5"]
subtopics: ["Human review workflows", "Aggregate vs segmented accuracy", "Stratified sampling", "Field-level confidence", "Calibration with labelled data", "Validation and verification"]
minutes: 30
last_reviewed: 2026-12-12
docs: ["https://docs.claude.com/en/docs/test-and-evaluate/develop-tests", "https://docs.claude.com/en/docs/test-and-evaluate/eval-tool"]
---
## Simple explanation

A factory reports "97% of products pass inspection". Sounds great — until you learn that one product line passes only 60% and nobody noticed because it is a small share of the total. **Averages hide problems.**

For AI extraction, a single accuracy number can hide that a particular **document type** or **field** is badly wrong. Before reducing human review, you must check accuracy **per type and per field**, and route uncertain cases to humans.

## Learn

### Aggregate metrics mislead

Overall 97% accuracy may combine: invoices 99%, purchase orders 98%, **handwritten delivery notes 71%**. Removing human review "because 97%" would ship many bad delivery-note extractions.

### Measure properly

- **Stratified random sampling:** sample from each stratum (document type, supplier, field) so small segments are measured, not drowned out.
- **Field-level accuracy:** `total_amount` 99.5%, `due_date` 92% → treat fields differently.
- **Labelled validation set:** human-verified answers to compare against.

### Confidence that means something

Ask for **field-level confidence** (e.g. `high/medium/low` or a score) — then **calibrate** it: on the labelled set, check that "high" really is ~99% correct, "medium" ~90%, etc. Uncalibrated self-reported confidence is not trustworthy on its own.

### Routing

| Case | Route |
|---|---|
| All critical fields high-confidence (calibrated) and validation passes | Straight-through |
| Any low-confidence critical field, validation failure, or conflict flag | Human review |
| New/rare document type | Human review until measured |
| Ongoing | Random audit sample of straight-through items to detect drift |

## Real-world example

**Invoice and document extraction agent.** A company wants to cut review from 100% to 10%. Analysis on 2,000 labelled documents: overall field accuracy 96.8%, but `tax_amount` on non-EU suppliers 84%. Calibration showed "high" confidence was 99.3% accurate, "medium" 88%. Policy: auto-approve when all critical fields are "high" and totals validate; review everything else and all non-EU tax fields; audit a 2% random sample weekly. Review load fell to 18% (not 10%) — an honest result that avoided shipping errors.

## Architecture

```
 extraction (+ field confidence + validation + conflict flags)
        │
        ▼ routing rules (calibrated on labelled data, per type & field)
   ┌──────────────┬──────────────────────────────┐
 straight-through   human review queue (low conf / failed checks / rare types)
        │                       │
        └── random audit sample ┴──▶ labelled data ──▶ recalibrate thresholds
```

## Python code

```python
import random
from collections import defaultdict

def stratified_sample(items: list[dict], key: str, per_stratum: int, seed: int = 7) -> list[dict]:
    """Sample evenly from each stratum (e.g. doc_type) so small groups are measured."""
    groups = defaultdict(list)
    for it in items:
        groups[it[key]].append(it)
    rng = random.Random(seed)
    return [x for g in groups.values() for x in rng.sample(g, min(per_stratum, len(g)))]

def accuracy_by(items: list[dict], key: str, field: str) -> dict:
    """items have predicted[field], gold[field] and a stratum key."""
    stats = defaultdict(lambda: [0, 0])
    for it in items:
        s = stats[it[key]]
        s[0] += it["predicted"][field] == it["gold"][field]
        s[1] += 1
    return {k: round(c / t, 3) for k, (c, t) in stats.items()}

def calibration(items: list[dict], field: str) -> dict:
    """Accuracy for each confidence level reported by the model."""
    stats = defaultdict(lambda: [0, 0])
    for it in items:
        lvl = it["confidence"][field]
        stats[lvl][0] += it["predicted"][field] == it["gold"][field]
        stats[lvl][1] += 1
    return {lvl: round(c / t, 3) for lvl, (c, t) in stats.items()}

def route(extraction: dict, critical=("total", "supplier_id", "due_date")) -> str:
    if extraction.get("conflict_detected") or extraction.get("validation_errors"):
        return "human_review"
    if any(extraction["confidence"][f] != "high" for f in critical):
        return "human_review"
    return "straight_through"
```

## Hands-on exercise

Project 5 includes `labelled.jsonl` (synthetic). Run `python evaluate.py` to print accuracy by document type and field, and calibration per confidence level. Decide routing thresholds and justify them in three sentences.

## Common mistakes

- Reducing review based on one aggregate accuracy figure.
- Trusting raw self-reported confidence without calibration.
- Simple random samples that barely include rare document types.
- No audit sampling after go-live (drift goes unnoticed).

## Exam tips

- "97% overall, can we remove human review?" → check accuracy per document type and field first (stratified sampling).
- Confidence must be calibrated against labelled data before routing on it.
- Route low-confidence and failed-validation items to humans; keep audit sampling.

## Summary

Aggregate accuracy hides weak segments. Measure with stratified samples per document type and field, calibrate field-level confidence on labelled data, route low-confidence/failed items to humans, and keep random audits to detect drift.

**Knowledge check:** Why use stratified rather than simple random sampling? (To measure small but important segments that a simple sample would under-represent.)
