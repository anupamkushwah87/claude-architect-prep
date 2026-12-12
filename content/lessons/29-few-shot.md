---
slug: few-shot
title: Few-shot prompting for consistency and judgement
day: 11
domain: 4
objectives: ["4.2"]
subtopics: ["Few-shot prompting", "Examples for ambiguous cases", "Format consistency", "Reducing hallucination in extraction", "Classification and extraction"]
minutes: 30
last_reviewed: 2026-12-12
docs: ["https://docs.claude.com/en/docs/build-with-claude/prompt-engineering/multishot-prompting"]
---
## Simple explanation

Explaining a filing system in words takes a page and people still file things wrongly. Showing **three filled-in examples** — including the tricky "this looks like an invoice but is actually a credit note" case — works much better.

**Few-shot prompting** = including a few worked examples in the prompt so Claude copies the **format** and learns the **judgement** for borderline cases.

## Learn

### When few-shot is the right tool

| Symptom | Few-shot helps? |
|---|---|
| Output format varies between runs despite instructions | ✅ Strongly |
| Borderline cases handled inconsistently | ✅ Examples that show the reasoning for ambiguous cases |
| Model invents values for fields absent from varied documents | ✅ Show examples where the correct output is `null` |
| A rule must hold 100% (compliance) | ❌ Use code enforcement |
| Model lacks knowledge/data | ❌ Provide the data (retrieval/tools) |

### Designing good examples

- **2–4 targeted examples**, not 20 random ones.
- Cover **ambiguous** cases and show *why* the decision was made — that is what generalises to new patterns.
- Vary surface details (wording, length, document layout) so the model doesn't copy irrelevant specifics.
- Include a **negative** example (what not to flag) to reduce false positives.
- Include a case where the correct value is **missing** → `null`, to stop fabrication.
- Wrap each in tags (`<example>`), and keep format identical to the desired output.

### Example: acceptable pattern vs real issue

```
<example>
<code>except Exception: logger.exception("sync failed"); raise</code>
<finding>NONE — exception is logged and re-raised; this is the team's accepted pattern.</finding>
</example>
<example>
<code>except Exception: pass</code>
<finding>error_handling | major | Exception silently swallowed; failures in sync() become invisible. Fix: log and re-raise or handle specific exceptions.</finding>
</example>
```

The pair teaches the boundary between acceptable and problematic — something prose struggles to convey.

## Real-world example

**Extract structured data from invoices.** Invoices from 300 suppliers have different layouts: some put the VAT number in the footer, some have no PO number at all. With instructions alone the model sometimes "found" a PO number by copying the invoice number. Adding three examples — one standard layout, one with the VAT number in the footer, one with **no PO number (`"po_number": null`)** — cut fabricated PO numbers from 6% to under 1%.

## Architecture

```
 system: task + criteria + output format
 <examples>
   <example> clear case → output </example>
   <example> AMBIGUOUS case → output + one-line reasoning </example>
   <example> missing field → null </example>
   <example> looks bad but acceptable → NONE </example>
 </examples>
 user: <document>new input</document>
```

## Python code

```python
import anthropic
client = anthropic.Anthropic()

EXAMPLES = """<examples>
<example><ticket>I was charged twice for order 7781.</ticket>
<label>billing</label><reason>Payment problem on a completed order.</reason></example>
<example><ticket>Cancel my order please, it hasn't shipped yet.</ticket>
<label>cancellation</label><reason>Order not shipped -> cancellation, not refund.</reason></example>
<example><ticket>The blender arrived broken, I want my money back.</ticket>
<label>refund</label><reason>Delivered item, customer wants money back. Damage alone does not make it 'technical'.</reason></example>
<example><ticket>The app logs me out every 5 minutes.</ticket>
<label>technical</label><reason>Product malfunction, no payment request.</reason></example>
</examples>"""

SYSTEM = ("Classify support tickets into exactly one label: billing, refund, cancellation, technical, other. "
          "Follow the reasoning shown in the examples for borderline cases. "
          "Answer as: <label>…</label><reason>one sentence</reason>\n" + EXAMPLES)

def classify(ticket: str) -> str:
    r = client.messages.create(model="claude-opus-5-5", max_tokens=300, system=SYSTEM,
                               output_config={"effort": "low"},
                               messages=[{"role": "user", "content": f"<ticket>{ticket}</ticket>"}])
    return "".join(b.text for b in r.content if b.type == "text")
```

Note the third example: it encodes a judgement ("damage alone does not make it technical") that would be clumsy as a rule.

## Hands-on exercise

In `labs/daily/day11_prompt_lab.py`, add two few-shot examples targeting the category with the lowest precision. Re-run the offline evaluation and compare precision/recall. Then add a deliberately misleading example and observe how a bad example hurts.

## Common mistakes

- Examples that all look alike → the model overfits on surface features.
- Only "happy path" examples → borderline cases still inconsistent.
- Format in examples differs from the requested format.
- Using few-shot to enforce hard business rules.

## Exam tips

- "Inconsistent output format/judgement despite clear instructions" → **few-shot examples**.
- "Model fabricates values when fields are missing" → examples with `null` + optional/nullable schema fields.
- Best examples target **ambiguous** cases and show the reasoning.

## Summary

Few-shot prompting adds 2–4 targeted examples that fix output format and teach judgement on borderline cases. Show reasoning for ambiguous cases, vary surface details, include negative and missing-value examples. Use code, not examples, for rules that must always hold.

**Knowledge check:** The model handles clear cases well but borderline ones inconsistently. What kind of examples help most? (Examples of the ambiguous cases with the reasoning for the decision.)
