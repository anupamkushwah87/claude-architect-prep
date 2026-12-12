"""Day 4 lab — hooks, prerequisite gates and structured errors in an agent loop.

Run:  python labs/daily/day04_hooks_and_gates.py --offline

Scenario A ($120 refund): the scripted model calls process_refund FIRST -> the gate blocks it
  -> model calls verify_identity -> refund succeeds.
Scenario B ($740 refund): verified, but the PreToolUse policy hook denies refunds > $500
  -> model escalates to a human with a handoff summary.
Scenario C: search_kb times out twice; the local retry hides the transient error.

The same policy is also written as a Claude Agent SDK hook callback (sdk_pre_tool_hook) and
unit-tested directly — hooks are plain async functions, so you can test them without a model.
"""
import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.lab import MODEL, banner, final_text, get_client, last_user_text, text, tool_call, tool_results  # noqa: E402

REFUND_LIMIT = 500.0
TOOLS = [
    {"name": "verify_identity", "description": "Verify the customer with their email and order ID. Must succeed before any account change.",
     "input_schema": {"type": "object", "properties": {"email": {"type": "string"}, "order_id": {"type": "string"}},
                      "required": ["email", "order_id"], "additionalProperties": False}},
    {"name": "process_refund", "description": "Refund an amount (USD) for a verified customer's order. Requires verify_identity first.",
     "input_schema": {"type": "object", "properties": {"order_id": {"type": "string"}, "amount": {"type": "number"}},
                      "required": ["order_id", "amount"], "additionalProperties": False}},
    {"name": "search_kb", "description": "Search the help-centre knowledge base. Returns up to 3 article titles and summaries.",
     "input_schema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"], "additionalProperties": False}},
    {"name": "escalate_to_human", "description": "Hand the case to a human agent with a structured summary. Use for policy exceptions or limits.",
     "input_schema": {"type": "object", "properties": {"reason": {"type": "string"}, "summary": {"type": "string"}},
                      "required": ["reason", "summary"], "additionalProperties": False}},
]


class Session:
    """Server-side state. The gate trusts THIS, never the model's claims."""
    def __init__(self):
        self.verified = False
        self.refunds: list[float] = []
        self.escalations: list[dict] = []
        self.kb_failures_left = 2


class ToolError(Exception):
    def __init__(self, category: str, message: str, retryable: bool = False):
        super().__init__(message)
        self.payload = {"error": category, "message": message, "retryable": retryable}


# ---------------- hooks (manual-loop versions) ----------------
def pre_tool(name: str, args: dict, s: Session) -> dict | None:
    """Return an error payload to BLOCK the call, or None to allow."""
    if name == "process_refund" and not s.verified:                         # prerequisite gate
        return {"error": "prerequisite", "message": "Customer not verified. Call verify_identity(email, order_id) first.",
                "retryable": True}
    if name == "process_refund" and args["amount"] > REFUND_LIMIT:         # policy hook
        return {"error": "policy", "message": f"Refunds above ${REFUND_LIMIT:.0f} need manager approval. "
                "Do not retry; call escalate_to_human with a summary.", "retryable": False}
    return None


def post_tool(name: str, result: dict) -> dict:
    """Normalise data before Claude sees it (timestamps -> ISO 8601 UTC)."""
    if "processed_at" in result and isinstance(result["processed_at"], (int, float)):
        result["processed_at"] = datetime.fromtimestamp(result["processed_at"], tz=timezone.utc).isoformat()
    return result


# ---------------- tools ----------------
def execute(name: str, args: dict, s: Session) -> dict:
    if name == "verify_identity":
        s.verified = args["email"].endswith("@example.com")
        return {"verified": s.verified}
    if name == "process_refund":
        s.refunds.append(args["amount"])
        return {"refund_id": f"R-{len(s.refunds):03d}", "amount": args["amount"], "processed_at": 1765540800}
    if name == "search_kb":
        for attempt in range(3):                                            # LOCAL bounded retry
            if s.kb_failures_left > 0:
                s.kb_failures_left -= 1
                print(f"    (search_kb transient timeout, retry {attempt + 1})")
                continue
            return {"articles": [{"title": "Refund policy", "summary": "Refunds within 30 days; >$500 needs approval"}]}
        raise ToolError("transient", "Knowledge base unavailable after 3 attempts; try later", retryable=True)
    if name == "escalate_to_human":
        s.escalations.append(args)
        return {"ticket": f"H-{len(s.escalations):03d}", "status": "queued"}
    raise ToolError("validation", f"Unknown tool {name}")


# ---------------- scripted model ----------------
def script(kw):
    user = kw["messages"][0]["content"]
    amount = 740 if "740" in user else 120
    calls = [m for m in kw["messages"] if m["role"] == "assistant"]
    res = tool_results(kw)
    last = json.loads(res[0]["content"]) if res else {}
    if not calls:
        if "policy" in user:
            return [tool_call("search_kb", query="refund policy")]
        return [text("I'll process that refund."), tool_call("process_refund", order_id="5521", amount=amount)]
    if last.get("error") == "prerequisite":
        return [tool_call("verify_identity", email="ana@example.com", order_id="5521")]
    if last.get("verified"):
        return [tool_call("process_refund", order_id="5521", amount=amount)]
    if last.get("error") == "policy":
        return [tool_call("escalate_to_human", reason="refund above limit",
                          summary=f"Verified customer ana@example.com, order 5521, requests ${amount} refund (limit ${REFUND_LIMIT:.0f}).")]
    if "ticket" in last:
        return [text(f"I've passed this to a manager (ticket {last['ticket']}); you'll hear back within one business day.")]
    if "refund_id" in last:
        return [text(f"Done — refund {last['refund_id']} for ${last['amount']:.2f} was processed at {last['processed_at']}.")]
    if "articles" in last:
        return [text("Our policy: refunds within 30 days; amounts over $500 need manager approval.")]
    raise AssertionError(f"unexpected state {last}")


client = get_client(script)


def run(user_text: str, s: Session, max_iterations: int = 8) -> str:
    messages = [{"role": "user", "content": user_text}]
    for _ in range(max_iterations):
        resp = client.messages.create(model=MODEL, max_tokens=1500, tools=TOOLS, messages=messages,
                                      system="You are a refunds agent. Verify identity before refunds. Escalate policy exceptions.")
        if resp.stop_reason != "tool_use":
            return final_text(resp)
        messages.append({"role": "assistant", "content": resp.content})
        results = []
        for b in resp.content:
            if b.type != "tool_use":
                continue
            blocked = pre_tool(b.name, b.input, s)
            if blocked:
                print(f"  BLOCKED {b.name}{b.input}: {blocked['message']}")
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": json.dumps(blocked), "is_error": True})
                continue
            try:
                out, err = post_tool(b.name, execute(b.name, b.input, s)), False
            except ToolError as e:
                out, err = e.payload, True
            print(f"  {b.name}{b.input} -> {out}")
            results.append({"type": "tool_result", "tool_use_id": b.id, "content": json.dumps(out), "is_error": err})
        messages.append({"role": "user", "content": results})
    raise RuntimeError("iteration cap")


# ---------------- the same policy as an Agent SDK hook ----------------
async def sdk_pre_tool_hook(input_data: dict, tool_use_id: str | None, context) -> dict:
    """Register with ClaudeAgentOptions(hooks={"PreToolUse": [HookMatcher(matcher="mcp__billing__process_refund", hooks=[sdk_pre_tool_hook])]})."""
    amount = input_data.get("tool_input", {}).get("amount", 0)
    if amount > REFUND_LIMIT:
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                       "permissionDecisionReason": f"Refunds above ${REFUND_LIMIT:.0f} need a manager; escalate."}}
    return {}


def self_test() -> None:
    s = Session()                                       # the gate holds whatever the model does
    assert pre_tool("process_refund", {"order_id": "1", "amount": 10}, s)["error"] == "prerequisite"
    s.verified = True
    assert pre_tool("process_refund", {"order_id": "1", "amount": 10}, s) is None
    assert pre_tool("process_refund", {"order_id": "1", "amount": 501}, s)["error"] == "policy"
    deny = asyncio.run(sdk_pre_tool_hook({"tool_name": "process_refund", "tool_input": {"amount": 740}}, None, None))
    assert deny["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert asyncio.run(sdk_pre_tool_hook({"tool_input": {"amount": 20}}, None, None)) == {}
    print("self-test passed: gate and hooks behave deterministically")


if __name__ == "__main__":
    self_test()
    for title, msg in [("A: $120 refund (gate)", "Please refund $120 for order 5521, I'm ana@example.com"),
                       ("B: $740 refund (policy hook -> escalation)", "Please refund $740 for order 5521, I'm ana@example.com"),
                       ("C: KB search with transient failures", "What's your refund policy?")]:
        banner(title)
        s = Session()
        print("FINAL:", run(msg, s))
        print(f"state: verified={s.verified} refunds={s.refunds} escalations={len(s.escalations)}")
