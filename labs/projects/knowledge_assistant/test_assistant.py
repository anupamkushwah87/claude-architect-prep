"""Tests for the knowledge assistant — no network."""
import pytest

from assistant import SYSTEM, KnowledgeAssistant, scripted
from common.lab import FakeClient
from kb import Retriever, load_chunks, pack_context


@pytest.fixture
def ka():
    return KnowledgeAssistant(FakeClient(scripted))


def test_chunks_carry_metadata():
    c = next(c for c in load_chunks() if c.id == "travel-policy-v3#hotels")
    assert c.meta["status"] == "current" and c.meta["effective"] == "2026-01-01" and "$250" in c.text


def test_retrieval_finds_the_right_section():
    top = Retriever(load_chunks()).search("home office stipend")[0][1]
    assert top.id == "remote-work#home-office-stipend"


def test_budget_drops_superseded_before_current():
    hits = Retriever(load_chunks()).search("hotel cap per night")
    chosen, notes = pack_context(hits, budget_tokens=120)
    assert [c.id for c in chosen] == ["travel-policy-v3#hotels", "expenses-faq#how-much-can-i-spend-on-a-hotel"]
    assert "left out travel-policy-v2#hotels (budget)" in notes
    assert any("security-handbook#passwords (weak match)" in n for n in notes)


def test_answer_cites_current_policy_and_reports_conflicts(ka):
    r = ka.ask("What is the hotel limit per night?")
    assert r["status"] == "answered" and "$250" in r["answer"]
    assert r["citations"][0]["chunk_id"] == "travel-policy-v3#hotels"
    assert any("expenses-faq" in " ".join(c["chunk_ids"]) for c in r["conflicts"])


def test_unofficial_source_is_labelled(ka):
    r = ka.ask("Can I expense a taxi to the airport?")
    assert r["citations"][0]["status"] == "unofficial" and "not policy" in r["answer"]


def test_ambiguous_question_asks_for_clarification(ka):
    r = ka.ask("How much leave do I get?")
    assert r["status"] == "needs_clarification" and "parental" in r["answer"]


def test_not_in_sources_escalates_to_document_owner(ka):
    r = ka.ask("Is there a mileage rate for using my own car for business travel?")
    assert r["status"] == "escalated" and r["ticket"]["route_to"].startswith("Finance")


def test_no_hits_escalates_without_calling_the_model():
    client = FakeClient(scripted)
    r = KnowledgeAssistant(client).ask("Is pet insurance covered?")
    assert r["status"] == "escalated" and client.calls == []


def test_explicit_human_request_is_honoured_immediately():
    client = FakeClient(scripted)
    r = KnowledgeAssistant(client).ask("Can I speak to a person please?")
    assert r["status"] == "escalated" and client.calls == []


def test_fabricated_quote_is_rejected_and_escalated():
    def fabricating(kw):
        return {"status": "answered", "answer": "Hotels are capped at $400.", "conflicts": [], "clarifying_question": None,
                "citations": [{"chunk_id": "travel-policy-v3#hotels", "quote": "capped at $400 per night"}]}
    r = KnowledgeAssistant(FakeClient(fabricating)).ask("What is the hotel limit per night?")
    assert r["status"] == "escalated" and r["rejected_citations"] and "$400" not in r["answer"]


def test_citation_to_chunk_not_in_context_is_rejected():
    def wrong_chunk(kw):
        return {"status": "answered", "answer": "x", "conflicts": [], "clarifying_question": None,
                "citations": [{"chunk_id": "leave-policy#annual-leave", "quote": "25 days"}]}
    r = KnowledgeAssistant(FakeClient(wrong_chunk)).ask("home office stipend?")
    assert r["status"] == "escalated"


def test_truncated_output_escalates():
    r = KnowledgeAssistant(FakeClient(lambda kw: ({}, "max_tokens"))).ask("home office stipend?")
    assert r["status"] == "escalated" and "max_tokens" in r["ticket"]["reason"]


def test_prompt_has_criteria_examples_and_cache_breakpoint():
    client = FakeClient(scripted)
    KnowledgeAssistant(client).ask("home office stipend?")
    system = client.calls[0]["system"][0]
    assert system["cache_control"] == {"type": "ephemeral"} and "not_in_sources" in SYSTEM and "Examples" in SYSTEM
