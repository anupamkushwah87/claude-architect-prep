"""Offline tests for Project 5. Run: python -m pytest -q"""
import json
from pathlib import Path

import pytest

from batch import build_requests
from evaluate import accuracy, calibration, load
from extract import business_errors, extract_with_retry, route, script
from common.lab import FakeClient

HERE = Path(__file__).parent


@pytest.fixture
def client():
    return FakeClient(script)


def run(client, n):
    return extract_with_retry(client, (HERE / f"samples/invoice_00{n}.txt").read_text(encoding="utf-8"))


def test_clean_invoice_goes_straight_through(client):
    r = run(client, 1)
    assert r["status"] == "ok" and r["attempts"] == 1 and r["route"] == "straight_through"


def test_missing_po_is_null_not_invented(client):
    assert run(client, 2)["data"]["po_number"] is None


def test_retry_with_feedback_fixes_quantity(client):
    r = run(client, 3)
    assert r["status"] == "ok" and r["attempts"] == 2
    feedback = client.calls[1]["messages"][-1]["content"]
    assert "quantity 3.0" in feedback and "re-read" in feedback        # specific, not "try again"


def test_inconsistent_source_is_flagged_not_forced(client):
    r = run(client, 4)
    assert r["data"]["conflict_detected"] is True
    assert r["data"]["stated_total"] == 1250.0                         # printed value preserved
    assert r["route"] == "human_review"


def test_business_rules():
    inv = {"stated_total": 10, "currency": "USD", "line_items": [{"quantity": 0, "unit_price": 5, "line_total": 5}]}
    errs = business_errors(inv)
    assert any("quantity must be > 0" in e for e in errs) and any("!= stated_total" in e for e in errs)


def test_low_confidence_routes_to_humans():
    inv = {"conflict_detected": False, "confidence": {"supplier_name": "high", "invoice_number": "high",
                                                      "stated_total": "medium", "line_items": "high"}}
    assert route(inv) == "human_review"


def test_retries_are_bounded():
    def always_wrong(kw):
        return {**script({"messages": [{"role": "user", "content": "INV-3310"}]}), "stated_total": 999.0}
    c = FakeClient(always_wrong)
    r = extract_with_retry(c, "INV-3310", max_retries=2)
    assert r["status"] == "needs_human_review" and len(c.calls) == 3


def test_batch_requests_have_unique_ids_and_schema():
    reqs = build_requests()
    assert [r["custom_id"] for r in reqs] == ["inv-001", "inv-002", "inv-003", "inv-004"]
    schema = reqs[0]["params"]["output_config"]["format"]["schema"]
    assert schema["additionalProperties"] is False and "po_number" in schema["required"]
    json.dumps(reqs)                                                     # serialisable


def test_segment_accuracy_reveals_weak_type():
    rows = load(HERE / "labelled.jsonl")
    by_type = accuracy(rows, "doc_type")
    assert by_type["handwritten_receipt"][0] < 0.9 < by_type["typed_invoice"][0]
    assert calibration(rows)["high"][0] > calibration(rows)["medium"][0]
