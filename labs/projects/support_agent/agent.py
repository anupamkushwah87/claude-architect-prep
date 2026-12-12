"""Customer Support Resolution Agent — manual agentic loop with gates, hooks and case facts.

Run:
    python agent.py --offline            # scripted model, deterministic demo of all control paths
    python agent.py                      # real Claude (credentials: `ant auth login` or ANTHROPIC_API_KEY)
    python agent.py "I want a refund for O-1001, my email is ana@example.com"

Objectives: 1.1 agentic loop, 1.4 enforcement/handoff, 1.5 hooks, 2.1/2.2 tools & errors,
            5.1 context (case facts survive trimming), 5.2 escalation.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common.lab import MODEL, banner, get_client, text, tool_call  # noqa: E402
from tools import TOOLS, Session, run_tool  # noqa: E402

SYSTEM = """You are the customer support agent for Kettle & Co, an online kitchenware shop.

Goal: resolve refund and order questions in as few turns as possible, accurately and politely.

How to work:
- Verify the customer (verify_customer) before discussing or changing any order. If they have not given
  their email and an order ID, ask for both in one message.
- Check the order with lookup_order before refunding, and refund only what is still refundable.
- If a tool returns an error, read its category: "prerequisite" or "validation" -> fix the input and continue;
  "policy" or "not_found" -> do not retry; explain, and escalate if the customer still needs help.
- Escalate with escalate_to_human when the customer asks for a person, when a policy blocks the request,
  or when you cannot resolve it. The human cannot see this chat: make the summary self-contained.
- The CASE FACTS block below is authoritative and survives when older messages are removed. Prefer it over
  your memory of the conversation.
- Never promise anything the tools did not confirm (refund IDs, timelines)."""

MAX_ITERATIONS = 10          # safety net, not the stopping rule (stop_reason is)
KEEP_EXCHANGES = 2           # user exchanges kept verbatim; older ones are dropped (case facts keep the essentials)


class SupportAgent:
    def __init__(self, client, model: str = MODEL):
        self.client, self.model = client, model
        self.session = Session()
        self.history: list[dict] = []
        self.facts: dict = {"customer": None, "orders": {}, "refunds": [], "handoffs": []}
        self.trace: list[str] = []

    # ---------------- context management (5.1) ----------------
    def _update_facts(self, name: str, result: dict, is_error: bool) -> None:
        if is_error:
            return
        if name == "verify_customer" and result.get("verified"):
            self.facts["customer"] = {"id": result["customer_id"], "name": result["name"]}
        elif name == "lookup_order":
            self.facts["orders"][result["order_id"]] = {k: result[k] for k in
                                                        ("total_usd", "status", "delivered_at", "refunded_usd")}
        elif name == "process_refund":
            self.facts["refunds"].append(result)
            self.facts["orders"].get(result["order_id"], {})["refunded_usd"] = \
                self.session.orders[result["order_id"]]["refunded"]
        elif name == "escalate_to_human":
            self.facts["handoffs"].append(result["ticket_id"])

    def _system(self) -> list[dict]:
        facts = "CASE FACTS (authoritative, maintained by the application):\n" + json.dumps(self.facts, indent=1)
        # stable prompt first (cacheable), volatile facts after the breakpoint
        return [{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}},
                {"type": "text", "text": facts}]

    def _trim(self) -> None:
        """Keep the last KEEP_EXCHANGES exchanges. Cut only at a plain user message so no
        tool_result is ever separated from its tool_use."""
        starts = [i for i, m in enumerate(self.history) if m["role"] == "user" and isinstance(m["content"], str)]
        if len(starts) > KEEP_EXCHANGES:
            self.history = self.history[starts[-KEEP_EXCHANGES]:]

    # ---------------- the loop (1.1) ----------------
    def send(self, user_text: str) -> str:
        self.history.append({"role": "user", "content": user_text})
        self._trim()
        for _ in range(MAX_ITERATIONS):
            resp = self.client.messages.create(model=self.model, max_tokens=2048, system=self._system(),
                                               tools=TOOLS, messages=self.history,
                                               output_config={"effort": "medium"})
            self.history.append({"role": "assistant", "content": resp.content})   # unchanged, incl. thinking
            if resp.stop_reason == "tool_use":
                results = []
                for b in resp.content:
                    if b.type != "tool_use":
                        continue
                    result, is_error = run_tool(b.name, dict(b.input), self.session)
                    self._update_facts(b.name, result, is_error)
                    self.trace.append(f"{b.name}({json.dumps(b.input)}) -> {'ERROR ' if is_error else ''}"
                                      f"{json.dumps(result)}")
                    results.append({"type": "tool_result", "tool_use_id": b.id,
                                    "content": json.dumps(result), "is_error": is_error})
                self.history.append({"role": "user", "content": results})     # ALL results in ONE message
                continue
            reply = "".join(b.text for b in resp.content if b.type == "text")
            if resp.stop_reason == "end_turn":
                return reply
            if resp.stop_reason == "max_tokens":
                return reply + "\n[truncated: reply hit max_tokens]"
            if resp.stop_reason == "refusal":
                return "I'm not able to help with that here. I've noted it for a human colleague."
            return reply or f"[stopped: {resp.stop_reason}]"
        # the safety net fired: hand over instead of looping forever
        result, _ = run_tool("escalate_to_human", {
            "customer_id": self.session.verified_customer, "order_id": None, "issue": user_text[:200],
            "amount_usd": None, "actions_taken": self.trace[-5:], "reason": "cannot_resolve",
            "recommended_action": "Review the case; the agent hit its iteration limit."}, self.session)
        return f"I've passed this to a colleague (ticket {result['ticket_id']})."


# ---------------------------------------------------------------- offline scripted model
def _block(b, key):
    return b.get(key) if isinstance(b, dict) else getattr(b, key, None)


def scripted_model(kwargs: dict):
    """A deterministic stand-in for Claude that reacts to the conversation like a careful (but initially
    over-eager) agent. It exists to exercise every control path of the loop offline."""
    msgs = kwargs["messages"]
    last_text_i = max(i for i, m in enumerate(msgs) if m["role"] == "user" and isinstance(m["content"], str))
    ask = msgs[last_text_i]["content"]
    all_text = " ".join(m["content"] for m in msgs if m["role"] == "user" and isinstance(m["content"], str))
    facts = json.loads(kwargs["system"][1]["text"].split("\n", 1)[1])
    calls, results = [], []                          # tool calls/results in the CURRENT exchange
    for m in msgs[last_text_i + 1:]:
        for b in (m["content"] if isinstance(m["content"], list) else []):
            if _block(b, "type") == "tool_use":
                calls.append((_block(b, "name"), _block(b, "input")))
            elif _block(b, "type") == "tool_result":
                results.append(json.loads(_block(b, "content")))
    last = results[-1] if results else None
    email = (re.findall(r"[\w.]+@[\w.]+\w", all_text) or [None])[-1]
    order = (re.findall(r"O-\d{4}", ask) or re.findall(r"O-\d{4}", all_text) or [None])[-1]

    if re.search(r"\b(human|person|manager)\b", ask, re.I):
        if not calls:
            return [tool_call("escalate_to_human", customer_id=(facts["customer"] or {}).get("id"), order_id=order,
                              issue="Customer asked to speak to a person.", amount_usd=None, actions_taken=[],
                              reason="customer_request", recommended_action="Contact the customer.")]
        return [text(f"Of course. A colleague will contact you {last['expected_response']} "
                     f"(ticket {last['ticket_id']}).")]
    if re.search(r"how long", ask, re.I):
        return [text("Card refunds usually show on your statement within 3-5 business days of processing.")]
    if re.search(r"status of my refund|refund (done|processed)|what did you refund", ask, re.I):
        if facts["refunds"]:                         # answered from CASE FACTS, not from (trimmed) history
            r = facts["refunds"][-1]
            return [text(f"Yes, refund {r['refund_id']} for ${r['amount_usd']:.2f} on {r['order_id']} was processed.")]
        return [text("I don't see a refund on this case yet. Which order is it about?")]
    if not (email and order):
        return [text("I can help with that. Please send the email on your account and the order ID.")]
    if not calls:                                    # over-eager first move: skips verification
        return [text("Let me check that order."), tool_call("lookup_order", order_id=order)]
    name, args = calls[-1]
    if last.get("error") == "prerequisite":
        return [tool_call("verify_customer", email=email, order_id=order)]
    if name == "verify_customer":
        if not last.get("verified"):
            return [text("Those details don't match our records. Could you double-check the email and order ID?")]
        return [tool_call("lookup_order", order_id=order)]
    if name == "lookup_order":
        refundable = round(last["total_usd"] - last["refunded_usd"], 2)
        reason = "damaged" if re.search(r"broken|damaged|crack", all_text, re.I) else "other"
        return [tool_call("process_refund", order_id=order, amount_usd=refundable, reason=reason)]
    if name == "process_refund" and last.get("error") == "policy":
        return [tool_call("escalate_to_human", customer_id=facts["customer"]["id"], order_id=order,
                          issue=f"Refund request for {order}.", amount_usd=args["amount_usd"],
                          actions_taken=["verified customer", f"looked up {order}", "refund blocked by policy limit"],
                          reason="policy_limit", recommended_action=f"Approve or decline a ${args['amount_usd']:.2f} refund.")]
    if name == "process_refund":
        return [text(f"Done: refund {last['refund_id']} for ${last['amount_usd']:.2f} on {order} has been "
                     "processed. It usually appears on your statement in 3-5 business days.")]
    if name == "escalate_to_human":
        return [text(f"This refund is above what I can approve, so I've passed it to a colleague "
                     f"(ticket {last['ticket_id']}); they'll reply {last['expected_response']}.")]
    return [text("Is there anything else I can help with?")]


CONVERSATION = [
    "Hi, my kettle O-1001 arrived cracked. I want a refund. Email: ana@example.com",
    "Thanks! Also the espresso machine, order O-1002, stopped working. Refund that too please.",
    "How long do refunds usually take to show up?",
    "Sorry, what was the status of my refund for the kettle again?",
]


def main(argv: list[str]) -> None:
    args = [a for a in argv[1:] if not a.startswith("--")]
    agent = SupportAgent(get_client(scripted_model, argv))
    for turn in (args or CONVERSATION):
        banner(f"Customer: {turn}")
        seen = len(agent.trace)
        reply = agent.send(turn)
        for t in agent.trace[seen:]:
            print("  tool:", t)
        print(f"Agent: {reply}\n")
    print("Kept in history:", len(agent.history), "messages | case facts:", json.dumps(agent.facts))
    if agent.session.handoffs:
        print("Handoff ticket:", json.dumps(agent.session.handoffs[-1], indent=1))


if __name__ == "__main__":
    main(sys.argv)
