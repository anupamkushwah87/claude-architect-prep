"""Tests for the research assistant — no network. Tool layer and checks are tested directly;
the full pipeline runs with the scripted models."""
import pytest

from common.lab import FakeClient, tool_call
from research import (Coordinator, SubQuestion, ToolBox, detect_conflicts, render_report, run_subagent, scripted)


@pytest.fixture(scope="module")
def out():
    return Coordinator(FakeClient(scripted)).run("Norland smart meters?")


def test_permission_error_is_structured_and_not_retryable():
    r = ToolBox().fetch_document("S5")
    assert r["error"] == "permission" and r["retryable"] is False


def test_transient_timeout_is_retried_locally():
    box = ToolBox()
    r = box.fetch_document("S7")
    assert "error" not in r and "S7" in box.fetched and any("retrying" in l for l in box.log)


def test_empty_search_is_a_valid_result_not_an_error():
    assert ToolBox().search_documents("savings money saved") == {"results": []}


def test_conflicts_detected_in_code():
    claims = [{"id": "C1", "metric": "m", "value": "42%"}, {"id": "C2", "metric": "m", "value": "51%"},
              {"id": "C3", "metric": "n", "value": "5"}, {"id": "C4", "metric": "n", "value": " 5 "}]
    assert detect_conflicts(claims) == {"m": ["C1", "C2"]}


def test_claims_from_unfetched_sources_are_rejected():
    def liar(kw):   # reports a claim without fetching anything
        return [tool_call("report_findings", claims=[{"statement": "x", "metric": "m", "value": "1", "as_of": "2026",
                                                      "source_id": "S1", "quote": "x"}], errors=[], coverage_note="")]
    r = run_subagent(FakeClient(liar), SubQuestion(id="Q1", question="q", search_hints=["a"]))
    assert r.claims == [] and r.rejected and r.status == "failed"


def test_subagents_get_only_their_brief():
    client = FakeClient(scripted)
    Coordinator(client).run("q")
    briefs = [c["messages"][0]["content"] for c in client.calls if "SUBQUESTION:" in str(c["messages"][0]["content"])]
    assert briefs and all(b.count("SUBQUESTION:") == 1 for b in briefs)
    assert not any("CLAIMS_JSON" in b or "QUESTION: q" in b for b in briefs)   # no coordinator context leaks


def test_gap_is_redelegated_once(out):
    assert any(e.startswith("gap: Q3") for e in out["events"])
    q3 = next(r for r in out["results"] if r.sq.id == "Q3")
    assert q3.claims and "--- re-delegated ---" in q3.tool_log


def test_permission_gap_is_reported_not_redelegated(out):
    q1 = next(r for r in out["results"] if r.sq.id == "Q1")
    assert q1.status == "partial" and q1.errors[0]["category"] == "permission"
    assert not any(e.startswith("gap: Q1") for e in out["events"])


def test_unknown_citations_are_dropped(out):
    cited = {i for s in out["synthesis"].summary for i in s.claim_ids}
    assert cited <= {c["id"] for c in out["claims"]}
    assert any("C99" in e for e in out["events"])


def test_every_claim_has_provenance_and_verified_quote(out):
    for c in out["claims"]:
        assert c["source_id"] and c["published"] and c["publisher"] and c["quote_verified"]


def test_report_sections_and_conflicts(out):
    md = render_report(out)
    for h in ("## Summary", "## Evidence", "## Conflicts", "## Coverage and gaps", "## Sources"):
        assert h in md
    assert "### adoption_rate" in md and "### bill_reduction" in md
    assert "no — permission" in md
