"""Tests for the support agent. No network: hooks are tested directly, the loop with the scripted model."""
import json

from agent import CONVERSATION, SupportAgent, scripted_model
from common.lab import FakeClient, text, tool_call
from tools import REFUND_LIMIT, Session, post_tool, pre_tool, run_tool


def verified() -> Session:
    s = Session()
    run_tool("verify_customer", {"email": "ana@example.com", "order_id": "O-1001"}, s)
    return s


def test_gate_blocks_unverified_refund():
    res, is_err = run_tool("process_refund", {"order_id": "O-1001", "amount_usd": 10, "reason": "damaged"}, Session())
    assert is_err and res["error"] == "prerequisite" and res["retryable"]


def test_verification_requires_matching_order():
    s = Session()
    res, _ = run_tool("verify_customer", {"email": "ana@example.com", "order_id": "O-2001"}, s)  # Ben's order
    assert res["verified"] is False and s.verified_customer is None


def test_other_customers_order_looks_like_not_found():
    res, is_err = run_tool("lookup_order", {"order_id": "O-2001"}, verified())
    assert is_err and res["error"] == "not_found" and not res["retryable"]


def test_policy_limit_blocks_large_refund_and_says_escalate():
    blocked = pre_tool("process_refund", {"order_id": "O-1002", "amount_usd": REFUND_LIMIT + 1, "reason": "damaged"},
                       verified())
    assert blocked["error"] == "policy" and "escalate_to_human" in blocked["message"]


def test_cannot_refund_more_than_remaining():
    s = verified()
    run_tool("process_refund", {"order_id": "O-1001", "amount_usd": 80, "reason": "damaged"}, s)
    res, is_err = run_tool("process_refund", {"order_id": "O-1001", "amount_usd": 20, "reason": "damaged"}, s)
    assert is_err and res["error"] == "validation" and "9.99" in res["message"]


def test_normaliser_produces_iso_dates_and_words():
    assert post_tool("lookup_order", {"delivered_at": "11/28/2026", "status": "DLV"}) == \
        {"delivered_at": "2026-11-28T00:00:00+00:00", "status": "delivered"}
    assert post_tool("lookup_order", {"delivered_at": 1796083200})["delivered_at"].startswith("2026-12-01")


def test_session_data_is_isolated():
    s = verified()
    run_tool("process_refund", {"order_id": "O-1001", "amount_usd": 5, "reason": "other"}, s)
    assert Session().orders["O-1001"]["refunded"] == 0.0


def test_full_conversation_paths():
    agent = SupportAgent(FakeClient(scripted_model))
    replies = [agent.send(t) for t in CONVERSATION]
    assert "R-0001" in replies[0]
    assert "H-0001" in replies[1] and agent.session.handoffs[0]["reason"] == "policy_limit"
    assert agent.session.handoffs[0]["amount_usd"] == 749.0           # self-contained handoff
    assert "R-0001" in replies[3]                                       # answered from case facts...
    assert not any("R-0001" in json.dumps(m["content"], default=str) for m in agent.history[:1])  # ...not history
    assert len(agent.session.refunds) == 1                              # the $749 refund never ran


def test_all_tool_results_go_back_in_one_user_message():
    def two_tools(kw):
        if kw["messages"][-1]["role"] == "user" and isinstance(kw["messages"][-1]["content"], str):
            return [tool_call("verify_customer", email="ana@example.com", order_id="O-1001"),
                    tool_call("lookup_order", order_id="O-1002")]
        return [text("ok")]
    agent = SupportAgent(FakeClient(two_tools))
    agent.send("hi")
    results = agent.history[2]["content"]
    assert [r["type"] for r in results] == ["tool_result", "tool_result"]


def test_iteration_cap_escalates_instead_of_looping():
    agent = SupportAgent(FakeClient(lambda kw: [tool_call("lookup_order", order_id="O-1001")]))
    reply = agent.send("loop forever")
    assert "ticket" in reply and agent.session.handoffs[0]["reason"] == "cannot_resolve"


def test_case_facts_are_after_cache_breakpoint():
    client = FakeClient(lambda kw: [text("hello")])
    SupportAgent(client).send("hi")
    system = client.calls[0]["system"]
    assert "cache_control" in system[0] and system[1]["text"].startswith("CASE FACTS")


def test_policy_cannot_be_bypassed_by_splitting():
    s = verified()
    first, err1 = run_tool("process_refund", {"order_id": "O-1002", "amount_usd": 374.5, "reason": "damaged"}, s)
    second, err2 = run_tool("process_refund", {"order_id": "O-1002", "amount_usd": 374.5, "reason": "damaged"}, s)
    assert not err1 and err2 and second["error"] == "policy"
