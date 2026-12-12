"""Day 5 lab — designing, validating and hardening tools (fully offline; no model needed).

Run:  python labs/daily/day05_tool_design.py

Part 1: three weak tools (lookup / get_info / process) vs rewritten, bounded tools.
        A toy keyword router stands in for "can a reader tell which tool fits?" — it flags
        requests where two tools match equally (ambiguous descriptions). It is a teaching
        proxy, not a model of how Claude selects tools.
Part 2: input validation + to_tool_result() with error categories and retryable flags.
"""
import json
import re

WEAK_TOOLS = {
    "lookup": "Looks up information.",
    "get_info": "Gets info about things in the system.",
    "process": "Processes a request.",
}

GOOD_TOOLS = {
    "find_customer": "Find ONE customer account by exact email address. Returns customer id, name and tier. "
                     "Use when the user gives an email or asks which account or tier they have. Not for orders.",
    "get_order_status": "Get status for ONE order by numeric order id: where it is (track), when it will be "
                        "delivered, items, and payments (paid, charged twice). Read-only.",
    "request_return": "Create a return or exchange request to send items back from an order received within "
                      "30 days (e.g. damaged, wrong size). Not for refunds of duplicate charges.",
}

REQUESTS = [
    "Where is my order 5521?", "Can I send back the shoes from order 7781?", "My email is ana@acme.com, what tier am I?",
    "Track order 1200 please", "I want to return a damaged item", "Look up customer bob@acme.com",
    "Was order 3311 paid twice?", "Exchange size M for L in order 4410", "Which account uses carla@acme.com?",
    "When will order 9001 be delivered?", "Start a return for order 5521", "Show the payments on order 6020",
]

STOP = {"the", "a", "my", "for", "is", "i", "in", "to", "of", "on", "be", "what", "when", "will", "from", "please", "which", "was", "can", "am"}


def words(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]+", s.lower()) if w not in STOP}


def route(request: str, tools: dict[str, str]) -> tuple[str | None, bool]:
    scores = sorted(((len(words(request) & words(desc)), name) for name, desc in tools.items()), reverse=True)
    best, second = scores[0], scores[1]
    ambiguous = best[0] == 0 or best[0] == second[0]
    return (None if ambiguous else best[1]), ambiguous


# ---------------- Part 2: validation and structured errors ----------------
class ToolError(Exception):
    def __init__(self, category: str, message: str, retryable: bool):
        super().__init__(message)
        self.category, self.retryable = category, retryable


ORDERS = {"5521": {"status": "delivered", "days_since_delivery": 12}, "7781": {"status": "delivered", "days_since_delivery": 45}}
CUSTOMERS = {"ana@acme.com": {"id": "C-1", "name": "Ana", "tier": "gold"}}


def find_customer(email: str) -> dict:
    if "@" not in email:
        raise ToolError("validation", f"'{email}' is not an email address; ask the user for their email", retryable=True)
    match = CUSTOMERS.get(email.lower())
    return {"found": match is not None, "customer": match}             # empty result is NOT an error


def get_order_status(order_id: str) -> dict:
    if not order_id.isdigit():
        raise ToolError("validation", "order_id must be digits only, e.g. '5521'", retryable=True)
    if order_id == "0000":
        raise ToolError("transient", "Order service timed out after 2 attempts; try again shortly", retryable=True)
    if order_id not in ORDERS:
        raise ToolError("not_found", f"No order {order_id}; ask the customer to re-check the number", retryable=False)
    return {"order_id": order_id, **ORDERS[order_id]}


def request_return(order_id: str, items: list[str]) -> dict:
    order = get_order_status(order_id)
    if order["days_since_delivery"] > 30:
        raise ToolError("business_rule", "Outside the 30-day return window; offer escalation for an exception", retryable=False)
    return {"return_id": f"RT-{order_id}", "items": items}


def to_tool_result(tool_use_id: str, fn, **kwargs) -> dict:
    try:
        return {"type": "tool_result", "tool_use_id": tool_use_id, "content": json.dumps(fn(**kwargs))}
    except ToolError as e:
        payload = {"error": e.category, "message": str(e), "retryable": e.retryable}
        return {"type": "tool_result", "tool_use_id": tool_use_id, "content": json.dumps(payload), "is_error": True}


CASES = [  # (fn, kwargs, expected is_error, expected category, expected retryable)
    (find_customer, {"email": "ana@acme.com"}, False, None, None),
    (find_customer, {"email": "nobody@acme.com"}, False, None, None),          # empty != error
    (find_customer, {"email": "ana at acme"}, True, "validation", True),
    (get_order_status, {"order_id": "55x"}, True, "validation", True),
    (get_order_status, {"order_id": "0000"}, True, "transient", True),
    (get_order_status, {"order_id": "4040"}, True, "not_found", False),
    (request_return, {"order_id": "7781", "items": ["shoes"]}, True, "business_rule", False),
    (request_return, {"order_id": "5521", "items": ["shirt"]}, False, None, None),
]

if __name__ == "__main__":
    print("PART 1 — routing clarity (weak vs rewritten descriptions)\n")
    weak_amb = good_amb = 0
    for r in REQUESTS:
        w, wa = route(r, WEAK_TOOLS)
        g, ga = route(r, GOOD_TOOLS)
        weak_amb += wa
        good_amb += ga
        print(f"{r:45s} weak={'AMBIGUOUS' if wa else w:12s} good={'AMBIGUOUS' if ga else g}")
    print(f"\nambiguous: weak={weak_amb}/12  rewritten={good_amb}/12")
    print("\nPART 2 — structured errors")
    for i, (fn, kw, err, cat, retry) in enumerate(CASES):
        r = to_tool_result(f"toolu_{i}", fn, **kw)
        body = json.loads(r["content"])
        ok = r.get("is_error", False) == err and (not err or (body["error"] == cat and body["retryable"] == retry))
        print(f"{'PASS' if ok else 'FAIL'} {fn.__name__}({kw}) -> {body}")
        assert ok
    print("\nall error-handling cases passed")
