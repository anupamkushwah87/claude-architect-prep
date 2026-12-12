---
slug: batch-processing
title: Batch processing with the Message Batches API
day: 12
domain: 4
objectives: ["4.5"]
subtopics: ["Batch processing", "Message Batches API", "custom_id correlation", "Synchronous vs batch decisions", "Handling failed batch items"]
minutes: 30
last_reviewed: 2026-12-12
docs: ["https://docs.claude.com/en/docs/build-with-claude/batch-processing", "https://docs.claude.com/en/api/creating-message-batches"]
---
## Simple explanation

Sending laundry to a service that returns it **within 24 hours at half price** is great for your weekly wash. It is a terrible idea for the shirt you need for a meeting in 20 minutes.

The **Message Batches API** is that laundry service: you submit many requests at once, they are processed asynchronously at about **50% of the normal price**, and results arrive **within 24 hours** (most finish sooner, but there is **no latency guarantee**).

## Learn

### Key facts

> **Official:** Batches support up to 100,000 requests or 256 MB per batch; most batches finish within 1 hour, maximum 24 hours; results are available for 29 days; all token usage is billed at 50%. Results can come back in **any order** — match them by `custom_id`.

### When to use batch vs synchronous

| Workflow | Choice | Why |
|---|---|---|
| Overnight tech-debt report on all repos | Batch | Nobody is waiting; 50% saving |
| Weekly audit of 50,000 support transcripts | Batch | Large, non-urgent |
| Pre-merge check that blocks developers | Synchronous | Developers wait; no SLA in batch |
| Live customer chat | Synchronous | Real time |
| Backfilling classification labels for last year | Batch | Bulk, offline |

### Limits that matter for design

- Each batch request is a **single** Messages call. A batch item cannot run a multi-turn agentic tool loop (you would need to resubmit with tool results in a new batch). Some features are excluded (e.g. streaming).
- Correlate results via `custom_id` (e.g. `"invoice-2026-000123"`), never by position.

### Handling failures

Results have types `succeeded`, `errored`, `canceled`, `expired`. Collect failed `custom_id`s, fix the cause (e.g. **chunk oversized documents**, correct a malformed request), and **resubmit only those**.

### Refine on a sample first

Before submitting 100,000 documents, run the prompt synchronously on ~50–200 representative samples, measure, and fix. A prompt bug multiplied by a full batch wastes a day and money.

### Fitting into SLAs

If a business needs results within 30 hours and the batch can take up to 24, submit at least 24 hours before the deadline (plus buffer for resubmitting failures) — e.g. submit in 4-hour windows so each window's results land in time.

## Real-world example

**Invoice extraction at scale.** A shared-services centre receives 60,000 invoices a week. Payment runs happen every Thursday. Design: invoices collected Monday–Tuesday are batch-processed Tuesday night (50% cost), failures resubmitted Wednesday morning, and urgent invoices flagged by AP clerks go through the synchronous path immediately. Monthly cost halves while meeting the Thursday deadline.

## Architecture

```
 sample (200) ─▶ synchronous prompt tuning ─▶ metrics OK?
                                                  │ yes
 60k docs ─▶ build Request(custom_id, params) ─▶ batches.create ─▶ poll status until "ended"
                                                                      │
                                     stream results (any order) ─▶ key by custom_id
                                                    │ succeeded ─▶ validate ─▶ store
                                                    │ errored/expired ─▶ fix (chunk/resize) ─▶ resubmit those IDs
```

## Python code

```python
import time
import anthropic
from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
from anthropic.types.messages.batch_create_params import Request

client = anthropic.Anthropic()

def submit(docs: dict[str, str]) -> str:
    batch = client.messages.batches.create(requests=[
        Request(custom_id=doc_id,                                    # correlation key
                params=MessageCreateParamsNonStreaming(
                    model="claude-opus-5-5", max_tokens=4000,
                    system="Extract invoice fields as JSON.",
                    messages=[{"role": "user", "content": f"<invoice>{text}</invoice>"}]))
        for doc_id, text in docs.items()])
    return batch.id

def collect(batch_id: str) -> tuple[dict, list[str]]:
    while client.messages.batches.retrieve(batch_id).processing_status != "ended":
        time.sleep(60)
    ok, failed = {}, []
    for item in client.messages.batches.results(batch_id):          # ANY order
        if item.result.type == "succeeded":
            ok[item.custom_id] = "".join(b.text for b in item.result.message.content if b.type == "text")
        else:                                                          # errored / canceled / expired
            failed.append(item.custom_id)
    return ok, failed

# results, failed = collect(submit(docs))
# resubmit only failures (e.g. after chunking oversized documents):
# submit({i: chunk(docs[i]) for i in failed})
```

## Hands-on exercise

`python labs/projects/invoice_extraction/batch.py --dry-run` builds the batch request file for the samples and prints the `custom_id`s and size. Modify it to split any document over 50,000 characters into chunks with `custom_id`s like `inv-7-part1`.

## Common mistakes

- Using batches for blocking/interactive workflows.
- Matching results to inputs by position.
- Resubmitting the whole batch when 1% failed.
- Running the first-ever version of a prompt on 100,000 documents.
- Expecting a multi-turn tool loop inside one batch item.

## Exam tips

- "Blocking pre-merge check" → synchronous, not batch.
- "Overnight / weekly / bulk / cost-sensitive / no one waiting" → batch.
- `custom_id` for correlation; resubmit only failures; tune prompts on a sample first.
- 50% cost, up to 24 h, no SLA.

## Summary

The Message Batches API processes large non-urgent workloads asynchronously at ~50% cost within 24 hours, without latency guarantees. Use it for overnight/bulk jobs, not blocking workflows. Correlate by `custom_id`, resubmit only failed items after fixing them, and refine prompts on a sample before scaling.

**Knowledge check:** A team wants to halve the cost of its blocking pre-merge review. Is batching appropriate? (No — no latency guarantee; developers would wait up to 24 hours.)
