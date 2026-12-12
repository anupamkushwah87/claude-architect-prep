---
slug: validation-retry
title: Schema validation, handling invalid responses and retry loops
day: 12
domain: 4
objectives: ["4.4"]
subtopics: ["Schema validation", "Handling invalid responses", "Output reliability", "Retry with error feedback", "When retries cannot help", "Self-check fields"]
minutes: 35
last_reviewed: 2026-12-12
docs: ["https://docs.claude.com/en/docs/build-with-claude/structured-outputs", "https://docs.claude.com/en/docs/test-and-evaluate/strengthen-guardrails/increase-consistency"]
---
## Simple explanation

A teacher returns a homework sheet with "Wrong" written on it. The student tries again — and makes the same mistake. Another teacher writes "Line 3: you added the tax twice; the total should be 118.00, not 136.00". The student fixes it immediately.

**Retry with error feedback** works the same way: when the output fails validation, send back the output **plus the exact errors**. But if the homework question asks for information that **isn't in the textbook**, no amount of retrying will produce the right answer — the right output is "not available".

## Learn

### Validation layers

1. **Schema** (structure/types) — guaranteed by structured outputs, or checked with Pydantic/JSON Schema.
2. **Field rules** — formats, ranges (date exists, quantity > 0).
3. **Cross-field rules** — line items sum to subtotal; due date after invoice date.
4. **External checks** — supplier exists in vendor master; PO number exists in ERP.

### Retry with feedback

Send the original document, the failed output and the **specific** errors:

```
Your previous extraction failed validation:
- calculated_total 1180.00 != stated_total 1080.00 (difference 100.00)
- line_items[2].quantity must be > 0 (got 0)
Re-read the document and correct only what is wrong. If the document itself is inconsistent,
set conflict_detected=true and explain in conflict_note.
```

Limit attempts (e.g. 2 retries), then route to a human.

### When retries won't help

| Error | Retry useful? |
|---|---|
| Format/structure mistake | ✅ |
| Misread value that is in the document | ✅ (point to it) |
| Information **absent** from the source | ❌ → null / "not_stated" / human |
| Source document itself contradictory | ❌ → flag `conflict_detected`, human review |

### Self-check fields

Ask the model to output both `stated_total` (as printed) and `calculated_total` (sum of extracted lines). A mismatch is either an extraction error (retry) or a genuine document error (flag). Similarly `conflict_detected: bool` + `conflict_note`.

### Learning from dismissed findings

For review systems, add a `detected_pattern` field (e.g. `"broad_except"`, `"sql_concat"`) to each finding. When developers dismiss findings, you can analyse **which patterns** cause false positives and fix those prompts specifically.

## Real-world example

**Generate validated business reports.** A finance team generates monthly variance reports. Validation checks every number in the narrative against the source table. First pass: 7% of reports contained a number not in the table. With a retry that listed the exact unsupported numbers ("'revenue grew 14%' — table shows 11.8%"), 95% were fixed on the first retry; the remainder were sent to an analyst.

## Architecture

```
 extract ─▶ validate (schema → field → cross-field → external)
              │ ok ──────────────────────────────▶ accept
              │ errors (fixable) ─▶ retry with document + previous output + exact errors (max N)
              │ info absent / source conflict ───▶ null / conflict flag ─▶ human review
```

## Python code

```python
import json
import anthropic
from pydantic import BaseModel, ValidationError

client = anthropic.Anthropic()

def business_errors(inv: dict) -> list[str]:
    errs = []
    calc = round(sum(li["line_total"] for li in inv["line_items"]), 2)
    if abs(calc - inv["stated_total"]) > 0.01 and not inv.get("conflict_detected"):
        errs.append(f"sum(line_total)={calc} != stated_total={inv['stated_total']}")
    for i, li in enumerate(inv["line_items"]):
        if li["quantity"] <= 0:
            errs.append(f"line_items[{i}].quantity must be > 0 (got {li['quantity']})")
        if abs(li["quantity"] * li["unit_price"] - li["line_total"]) > 0.01:
            errs.append(f"line_items[{i}]: quantity*unit_price != line_total")
    return errs

def extract_with_retry(doc: str, schema: dict, max_retries: int = 2) -> dict:
    messages = [{"role": "user", "content": f"<invoice>\n{doc}\n</invoice>\nExtract the invoice."}]
    for attempt in range(max_retries + 1):
        resp = client.messages.create(
            model="claude-opus-5-5", max_tokens=8000, messages=messages,
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}})
        text = next(b.text for b in resp.content if b.type == "text")
        data = json.loads(text)                                   # syntax guaranteed by the schema
        errors = business_errors(data)
        if not errors:
            return {"status": "ok", "data": data, "attempts": attempt + 1}
        messages += [{"role": "assistant", "content": text},
                     {"role": "user", "content": "Validation failed:\n- " + "\n- ".join(errors) +
                      "\nCorrect only these problems. If the invoice itself is inconsistent, set "
                      "conflict_detected=true and explain in conflict_note."}]
    return {"status": "needs_human_review", "data": data, "errors": errors}
```

## Hands-on exercise

Project 5: `python extract.py samples/invoice_003.txt --offline` — the scripted model's first answer has a quantity error; watch the retry fix it. Sample 004 is genuinely inconsistent (the printed total is wrong): confirm it ends in `conflict_detected` / human review rather than looping.

## Common mistakes

- Retrying with "try again" and no error details.
- Unlimited retries.
- Retrying when the data simply isn't in the document.
- Not distinguishing extraction errors from source-document errors.

## Exam tips

- Best retry = original input + failed output + **specific validation errors**.
- Missing information → retries are futile; use null/flags/human review.
- `stated_total` vs `calculated_total` and `conflict_detected` are classic self-correction patterns.
- `detected_pattern` fields help analyse dismissed findings.

## Summary

Validate in layers (schema, field, cross-field, external). Retry a limited number of times with the exact errors and the previous output; don't retry for absent information or contradictory sources — flag and route to humans. Self-check fields make validation easy and explainable.

**Knowledge check:** Validation fails because the contract simply doesn't state a termination date. Retry? (No — return null/"not_stated" or route to review.)
