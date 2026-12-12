"""Day 2 lab — a manual agentic loop (Messages API).

Run:  python labs/daily/day02_agent_loop.py --offline

The offline script: (1) says "done with step one" while STILL calling tools (a trap for
text-based stop checks), (2) requests two orders in parallel, (3) gets an is_error result for
an unknown order, (4) answers with end_turn.

Exercises (lessons 4 & 5): break the stop rule on purpose, send results in separate messages,
add a result-trimming wrapper and compare token estimates.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.lab import MODEL, banner, final_text, get_client, text, tool_call, tool_results, turn_count  # noqa: E402

ORDERS = {
    "5521": {"order_id": "5521", "status": "delivered", "payments": [49.0, 49.0], "warehouse_code": "W-17",
             "internal_notes": "x" * 400},
    "5522": {"order_id": "5522", "status": "shipped", "payments": [19.0], "warehouse_code": "W-02",
             "internal_notes": "y" * 400},
}

TOOLS = [{
    "name": "lookup_order",
    "description": ("Get status and payments for ONE order by its numeric ID (e.g. '5521'). Use whenever the "
                    "customer mentions an order number; never guess order details. Returns status and payments."),
    "input_schema": {"type": "object", "additionalProperties": False,
                     "properties": {"order_id": {"type": "string", "description": "Digits only"}},
                     "required": ["order_id"]},
}]


class ToolFailure(Exception):
    pass


def lookup_order(order_id: str) -> dict:
    if order_id not in ORDERS:
        raise ToolFailure(f"not_found: order {order_id} does not exist; ask the customer to re-check the number")
    return ORDERS[order_id]


def trim(result: dict) -> dict:
    """Return only what the agent needs (exercise 3: compare token estimates)."""
    return {k: result[k] for k in ("order_id", "status", "payments")}


def run_tool(name: str, args: dict) -> str:
    if name == "lookup_order":
        return json.dumps(trim(lookup_order(**args)))
    raise ToolFailure(f"unknown tool {name}")


def script(kw):
    n = turn_count(kw)
    if n == 0:
        return [text("Sure — done with step one (reading your message). Let me check both orders."),
                tool_call("lookup_order", order_id="5521"), tool_call("lookup_order", order_id="5522")]
    if n == 1:
        assert len(tool_results(kw)) == 2, "both results must arrive in ONE user message"
        return [text("Let me also check the order you mentioned last."), tool_call("lookup_order", order_id="9999")]
    if n == 2:
        err = tool_results(kw)[0]
        assert err.get("is_error"), "failed tool calls must come back with is_error=True"
        return [text("Order 5521 shows two payments of $49 — a duplicate charge; 5522 is shipped. "
                     "I couldn't find order 9999 — could you re-check that number?")]
    raise AssertionError("loop should have ended")


client = get_client(script)


def run_agent(user_text: str, max_iterations: int = 10) -> str:
    messages = [{"role": "user", "content": user_text}]
    for i in range(max_iterations):                                   # guard, not the stop rule
        resp = client.messages.create(model=MODEL, max_tokens=2000, tools=TOOLS, messages=messages)
        print(f"[iter {i}] stop_reason={resp.stop_reason} blocks={[b.type for b in resp.content]}")
        if resp.stop_reason == "end_turn":                            # primary stop rule
            return final_text(resp)
        if resp.stop_reason == "pause_turn":
            messages.append({"role": "assistant", "content": resp.content})
            continue
        if resp.stop_reason != "tool_use":
            raise RuntimeError(f"unexpected stop_reason {resp.stop_reason}")
        messages.append({"role": "assistant", "content": resp.content})
        results = []
        for b in resp.content:
            if b.type == "tool_use":
                try:
                    out, err = run_tool(b.name, b.input), False
                except ToolFailure as e:
                    out, err = str(e), True
                print(f"    tool {b.name}({b.input}) -> {'ERROR ' if err else ''}{out[:80]}")
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": out, "is_error": err})
        messages.append({"role": "user", "content": results})        # ALL results, ONE message
    raise RuntimeError("iteration cap reached — escalate to a human")


if __name__ == "__main__":
    banner("Agent loop")
    raw, slim = len(json.dumps(ORDERS["5521"])) // 4, len(json.dumps(trim(ORDERS["5521"]))) // 4
    print(f"token estimate per lookup: raw={raw} trimmed={slim}\n")
    answer = run_agent("I was charged twice for order 5521. Also what about 5522 and 9999?")
    print("\nFINAL:", answer)
