"""Project 5 — prepare / submit / collect a Message Batches job for invoice extraction.

    python batch.py --dry-run          # build requests, print custom_ids and size, write batch_requests.jsonl
    python batch.py --submit           # submit (needs credentials) and print the batch id
    python batch.py --collect <id>     # poll until ended, validate each result, list failures to resubmit

Batches: ~50% cheaper, up to 24h, results in ANY order (match by custom_id), kept 29 days.
"""
import json
import sys
import time
from pathlib import Path

import anthropic
from anthropic.lib._parse._transform import transform_schema
from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
from anthropic.types.messages.batch_create_params import Request

from extract import MODEL, SYSTEM, Invoice, business_errors

HERE = Path(__file__).resolve().parent
SCHEMA = transform_schema(Invoice)                      # same strict schema messages.parse() would send


def build_requests(folder: Path = HERE / "samples") -> list[Request]:
    reqs = []
    for p in sorted(folder.glob("*.txt")):
        reqs.append(Request(
            custom_id=f"inv-{p.stem.split('_')[-1]}",      # correlation key (unique within the batch)
            params=MessageCreateParamsNonStreaming(
                model=MODEL, max_tokens=8000, system=SYSTEM,
                output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
                messages=[{"role": "user", "content": f"<invoice>\n{p.read_text(encoding="utf-8")}\n</invoice>\nExtract the invoice."}])))
    return reqs


def dry_run() -> list[Request]:
    reqs = build_requests()
    body = "\n".join(json.dumps(r) for r in reqs)
    (HERE / "batch_requests.jsonl").write_text(body + "\n", encoding="utf-8")
    ids = [r["custom_id"] for r in reqs]
    assert len(ids) == len(set(ids)), "custom_id must be unique"
    print(f"{len(reqs)} requests, {len(body.encode()) / 1024:.1f} KiB (limit 256 MB / 100,000 requests)")
    print("custom_ids:", ids)
    return reqs


def submit() -> str:
    batch = anthropic.Anthropic().messages.batches.create(requests=build_requests())
    print("submitted", batch.id, batch.processing_status)
    return batch.id


def collect(batch_id: str) -> tuple[dict, list[str]]:
    client = anthropic.Anthropic()
    while client.messages.batches.retrieve(batch_id).processing_status != "ended":
        time.sleep(60)
    ok, failed = {}, []
    for item in client.messages.batches.results(batch_id):                  # ANY order
        if item.result.type != "succeeded":                                 # errored / canceled / expired
            failed.append(item.custom_id)
            continue
        data = json.loads(next(b.text for b in item.result.message.content if b.type == "text"))
        if business_errors(data):
            failed.append(item.custom_id)                                   # retry with feedback or review
        else:
            ok[item.custom_id] = data
    print(f"{len(ok)} valid, {len(failed)} to retry or review: {failed}")
    return ok, failed


if __name__ == "__main__":
    if "--submit" in sys.argv:
        submit()
    elif "--collect" in sys.argv:
        collect(sys.argv[sys.argv.index("--collect") + 1])
    else:
        dry_run()
