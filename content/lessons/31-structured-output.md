---
slug: structured-output
title: Structured output with JSON schemas and tool use
day: 12
domain: 4
objectives: ["4.3"]
subtopics: ["Structured output", "JSON output", "JSON schemas", "Claude tool-use prompting for structure", "Nullable and optional fields", "Enums with other/unclear", "tool_choice for structure"]
minutes: 40
last_reviewed: 2026-12-12
docs: ["https://docs.claude.com/en/docs/build-with-claude/structured-outputs", "https://docs.claude.com/en/docs/agents-and-tools/tool-use/implement-tool-use"]
---
## Simple explanation

Asking a model "reply in JSON" is like asking someone to fill in a form **from memory** — they usually get it right, but sometimes a bracket is missing or a field is renamed. **Structured outputs** hand them the **actual form with fixed boxes**: the output is guaranteed to match your JSON Schema.

But the form only guarantees the **boxes are filled in the right shape**. It can't guarantee the **number in the box is true**. That's why you still validate meaning (next lesson).

## Learn

### Three ways to get JSON, from weakest to strongest

| Method | Guarantee |
|---|---|
| "Respond with JSON only" in the prompt | None — usually valid, occasionally broken |
| **Tool use as a schema** (define an `extract_invoice` tool; read its `input`) | Shape follows the tool schema; with `strict: true` the input is guaranteed to validate |
| **Structured outputs** (`output_config.format` with `json_schema`, or `client.messages.parse(output_format=Model)`) | Response text is guaranteed to be valid JSON matching the schema |

> **Official:** `output_config: {"format": {"type": "json_schema", "schema": …}}` constrains the response; `strict: true` on a tool guarantees its input validates. The old `output_format` request parameter on `messages.create` is deprecated (the Python SDK's `messages.parse(output_format=PydanticModel)` helper is the recommended way).

### Syntax vs semantics

Schemas eliminate **syntax** errors (missing braces, wrong types, missing required keys). They do **not** prevent **semantic** errors: line items that don't add up to the total, a date in the wrong field, a value invented because the field was required.

### Schema design rules

| Rule | Why |
|---|---|
| Make a field **nullable** (`["string","null"]`) when the source may not contain it | A required non-null field forces the model to invent a value |
| Use **enums** for categories, plus `"other"` with an `other_detail` string | Keeps categories clean while handling the unexpected |
| Add `"unclear"` / `"not_stated"` values where ambiguity is real | Honest uncertainty instead of guessing |
| `additionalProperties: false` | No surprise keys |
| Add self-check fields (`calculated_total`, `conflict_detected`) | Enables validation (next lesson) |
| Describe fields (`description`) with formats/examples | The model reads them like instructions |

### tool_choice and structure (concept + current models)

When using tools for structure: `tool_choice: auto` may return text instead of calling the tool; `any` forces *some* tool (useful when several extraction schemas exist and the document type is unknown); forcing a named tool guarantees *that* extraction runs first. **On Claude Opus 5.5 / Sonnet 5.5 forced choice returns a 400** — use `output_config.format`, or `auto` + strict tool + an instruction, and check for a tool_use block.

## Real-world example

**Convert unstructured documents into JSON.** An insurer converts adjuster notes into a claim record. A first version with "return JSON" failed to parse 2% of the time and filled `police_report_number` with made-up IDs when none existed. Switching to structured outputs removed parse failures entirely; making `police_report_number` nullable and adding the instruction "use null if not stated" eliminated invented IDs.

## Architecture

```
 document ─▶ messages.create(output_config.format = JSON Schema)   (or strict tool)
                        │ guaranteed: valid JSON, matches schema   (SYNTAX ✔)
                        ▼
              business validation in code   (SEMANTICS: totals, dates, cross-field rules)
                        │ fail ─▶ retry with specific errors (Lesson: validation-retry)
                        ▼ pass
                    store / downstream
```

## Python code

```python
from typing import Literal
from pydantic import BaseModel, Field
import anthropic

class LineItem(BaseModel):
    description: str
    quantity: float
    unit_price: float
    line_total: float

class Invoice(BaseModel):
    supplier_name: str
    invoice_number: str
    invoice_date: str = Field(description="ISO 8601 date, e.g. 2026-03-01")
    po_number: str | None = Field(description="Purchase order number; null if not printed on the invoice")
    currency: Literal["USD", "EUR", "GBP", "other"]
    currency_other: str | None = Field(description="Only when currency is 'other'")
    line_items: list[LineItem]
    stated_total: float = Field(description="Total exactly as printed on the invoice")
    calculated_total: float = Field(description="Sum of line_total values you extracted")

client = anthropic.Anthropic()

def extract(invoice_text: str) -> Invoice:
    resp = client.messages.parse(                       # validates against the Pydantic model
        model="claude-opus-5-5",
        max_tokens=8000,
        output_config={"effort": "low"},
        system="Extract invoice data. Never invent values: use null when a field is not present.",
        messages=[{"role": "user", "content": f"<invoice>\n{invoice_text}\n</invoice>"}],
        output_format=Invoice,
    )
    return resp.parsed_output                          # a validated Invoice instance
```

Equivalent raw-schema form: pass `output_config={"format": {"type": "json_schema", "schema": {...}}}` to `messages.create` and `json.loads` the first text block.

## Hands-on exercise

Project 5 (`labs/projects/invoice_extraction`): run `python extract.py samples/invoice_002.txt --offline`. Sample 002 has no PO number — confirm the output has `"po_number": null`. Then change the schema to make `po_number` a required non-null string and explain what risk you just introduced.

## Common mistakes

- Believing a schema guarantees correct values.
- Required non-nullable fields for data that's often absent → fabrication.
- Enums without an `other` escape hatch → wrong forced categories.
- Using forced `tool_choice` on models that reject it.

## Exam tips

- "Eliminate JSON syntax/parse errors" → tool use with a schema / structured outputs.
- "Model invents values for missing fields" → nullable/optional fields (+ instruction / few-shot).
- "Totals don't add up even though JSON is valid" → semantic validation, not a better schema.
- Multiple possible document types, must get structure → `tool_choice: any` (concept) / structured outputs.

## Summary

Use structured outputs or strict tool schemas to guarantee valid, schema-conformant JSON. Design schemas with nullable fields for absent data, enums with `other`/`unclear`, and self-check fields. Schemas remove syntax errors only; semantic correctness needs validation in code.

**Knowledge check:** Output is always valid JSON, yet some `po_number` values are invented. Fix? (Make the field nullable and instruct/show null when absent.)
