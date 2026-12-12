---
slug: prompt-fundamentals
title: Prompt engineering fundamentals and explicit criteria
day: 11
domain: 4
objectives: ["4.1"]
subtopics: ["What is prompt engineering?", "Anatomy of a good prompt", "System prompts and user prompts", "Role-based prompting", "Contextual prompting", "Zero-shot prompting", "XML tags and structured prompts", "Prompt templates", "Explicit criteria to reduce false positives", "Chain-of-thought and reasoning controls"]
minutes: 45
last_reviewed: 2026-12-12
docs: ["https://docs.claude.com/en/docs/build-with-claude/prompt-engineering/overview", "https://docs.claude.com/en/docs/build-with-claude/prompt-engineering/use-xml-tags", "https://docs.claude.com/en/docs/build-with-claude/extended-thinking"]
---
## Simple explanation

A prompt is a **work order**. Hand a contractor a note saying "fix the bathroom, be careful" and you'll get something — maybe not what you wanted. Hand them "replace the cracked tile left of the sink with the spare tiles in the garage; don't touch the plumbing; finish by 5 pm; send a photo" and you'll get exactly that.

**Prompt engineering** is writing clear work orders for Claude: who it is acting as, what the task is, what context it needs, **exact criteria** for good output, and the format to return.

## Learn

### Anatomy of a good prompt

| Part | Example |
|---|---|
| Role (system) | "You are a senior code reviewer for a payments company." |
| Task | "Review the diff below for defects." |
| Context | Team conventions, what the code does, who reads the output |
| **Explicit criteria** | "Report: bugs, security issues, missing error handling. Skip: style, naming, minor refactors." |
| Examples (optional) | 2–4 targeted examples (next lesson) |
| Output format | "For each finding: file, line, severity (critical/major/minor), issue, fix." |
| Data, clearly delimited | `<diff>…</diff>` |

**System prompt** = standing role, rules and format. **User prompt** = this request and its data.

### Explicit criteria beat vague instructions

| Vague | Explicit |
|---|---|
| "Be conservative." | "Only report an issue if you can point to the exact line and describe a concrete input that triggers it." |
| "Only high-confidence findings." | "Report: null dereferences, SQL injection, unhandled exceptions on I/O. Do not report: style, naming, comments, TODOs." |
| "Flag inaccurate comments." | "Flag a comment only when it contradicts the code's actual behaviour; ignore comments that are merely brief." |

Vague confidence instructions don't move precision much; the model's notion of "conservative" is not yours. Categorical criteria and examples do.

### False positives erode trust

If one category (e.g. "documentation accuracy") produces many false positives, developers start ignoring **all** findings. Practical fix: **temporarily disable** that category, improve its prompt with examples on a test set, then re-enable — while keeping the accurate categories running.

### Severity definitions with examples

Define each level with a concrete code example: *critical* = exploitable or data loss (e.g. string-formatted SQL with user input); *major* = wrong result in normal use; *minor* = edge-case robustness. This makes severity consistent between runs.

### XML tags and templates

Delimit data with tags (`<document>`, `<diff>`, `<customer_message>`) so instructions and data never blur. Build **templates** with placeholders and fill them in code.

### Zero-shot, reasoning and "chain of thought"

- **Zero-shot:** instructions only, no examples — fine for clear tasks.
- **Reasoning:** current Claude models think adaptively; you control depth with **effort** (`output_config: {"effort": "low"|"medium"|"high"|...}`) rather than fixed thinking budgets. For extraction/classification, low effort is often enough; for complex analysis, raise it.

> **Version note:** older guides recommend "think step by step" prompts or `budget_tokens`; on current models (e.g. Opus 5.5) `budget_tokens` is rejected and adaptive thinking + effort is the control. Asking the model to *show* reasoning in the output is still useful when you need an audit trail.

## Real-world example

**Classify customer support requests.** A retailer's classifier mislabels 12% of tickets. Before: "Classify this ticket into the right category." After: system prompt defines each category with inclusion/exclusion criteria ("**refund**: customer wants money back for a completed order; NOT order cancellations before shipping → **cancellation**"), output is one enum value plus a confidence, the ticket is wrapped in `<ticket>` tags. Error rate drops to 4% before any few-shot examples are added.

## Architecture

```
 system: role + rules + criteria (report X / skip Y) + severity definitions + output format
 user:   <context>…</context> <data>…</data>  + task
          │
          ▼  model (effort tuned per task)
 output: structured (format specified)  ──▶ measured on a labelled test set ──▶ iterate
```

## Python code

Before and after — same model, same diff:

```python
import anthropic
client = anthropic.Anthropic()

WEAK_SYSTEM = "You are a code reviewer. Be thorough but conservative and only report important issues."

STRONG_SYSTEM = """You review Python diffs for a payments service.
REPORT only these categories:
- bug: code that produces a wrong result or crashes for a realistic input (name the input)
- security: injection, secrets in code, missing authorisation checks
- error_handling: I/O or network calls without handling for failure
DO NOT REPORT: style, naming, formatting, comments, TODOs, performance micro-optimisations.
SEVERITY: critical = exploitable or data loss; major = wrong result in normal use; minor = rare edge case.
If you cannot point to a specific line and a concrete triggering input, do not report it.
Output one line per finding: <file>:<line> | <category> | <severity> | <issue> | <fix>. Output NONE if no findings."""

def review(system: str, diff: str) -> str:
    r = client.messages.create(
        model="claude-opus-5-5", max_tokens=4000, system=system,
        output_config={"effort": "medium"},                       # reasoning depth control
        messages=[{"role": "user", "content": f"<diff>\n{diff}\n</diff>\nReview this diff."}])
    return "".join(b.text for b in r.content if b.type == "text")
```

## Hands-on exercise

`python labs/daily/day11_prompt_lab.py --offline` compares a weak and a strong ticket-classification prompt on 24 labelled tickets and prints precision/recall per category. Then: rewrite the weakest category definition, re-run, and record the change.

## Common mistakes

- "Be careful / conservative / only important" instead of criteria.
- Mixing instructions with data without delimiters.
- Changing several prompt elements at once, then not knowing what helped.
- Judging a prompt on two examples instead of a labelled test set.

## Exam tips

- Too many false positives → **explicit categorical criteria** (what to report/skip) and defined severities; not "add a confidence threshold instruction".
- One noisy category destroying trust → disable it temporarily while improving it.
- XML tags separate data from instructions.

## Summary

A good prompt states role, task, context, explicit report/skip criteria, severity definitions, output format and clearly delimited data. Explicit criteria improve precision far more than vague caution. Control reasoning depth with effort on current models, and measure prompts on labelled data.

**Knowledge check:** "Be conservative" did not reduce false positives. What should replace it? (Explicit categories to report and to skip, with concrete definitions.)
