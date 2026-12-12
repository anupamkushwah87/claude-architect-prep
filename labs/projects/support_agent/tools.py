"""Tools, data and hooks for the support agent.

Everything the model can *do* lives here, and every rule that must hold 100% of the time is
enforced in code (pre_tool hook), not in the prompt:
  * identity verification is a prerequisite for any account read/write   (objective 1.4)
  * refunds above REFUND_LIMIT are blocked and must be escalated          (objective 1.5)
  * tool results are normalised before Claude sees them                   (objective 1.5)
  * errors are structured: category, message, retryable                   (objective 2.2)
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from datetime import datetime, timezone

REFUND_LIMIT = 500.00

# ---------------------------------------------------------------- demo data ("the backend")
# Deliberately messy, like real legacy systems: mixed timestamp formats and status codes.
CUSTOMERS = {
    "C-100": {"name": "Ana Silva", "email": "ana@example.com"},
    "C-200": {"name": "Ben Okafor", "email": "ben@example.com"},
}
ORDERS = {
    "O-1001": {"customer_id": "C-100", "total": 89.99, "status": "DLV", "delivered": 1796083200,     # epoch
               "items": ["Ceramic kettle"], "refunded": 0.0},
    "O-1002": {"customer_id": "C-100", "total": 749.00, "status": "DLV", "delivered": "11/28/2026",  # US date
               "items": ["Espresso machine"], "refunded": 0.0},
    "O-2001": {"customer_id": "C-200", "total": 35.00, "status": "SHP", "delivered": None,
               "items": ["Filter papers x3"], "refunded": 0.0},
}
STATUS_CODES = {"DLV": "delivered", "SHP": "shipped", "PRC": "processing", "CXL": "cancelled"}

TOOLS = [
    {
        "name": "verify_customer",
        "description": ("Verify the person you are talking to. Input: the email on the account AND one order ID they "
                        "quote. Returns {verified, customer_id}. Must succeed before lookup_order, process_refund or "
                        "any other account action. Do not guess emails or order IDs: ask the customer."),
        "input_schema": {"type": "object", "properties": {
            "email": {"type": "string", "description": "Email address as given by the customer"},
            "order_id": {"type": "string", "description": "Order ID such as O-1001"}},
            "required": ["email", "order_id"], "additionalProperties": False},
    },
    {
        "name": "lookup_order",
        "description": ("Get one order of the VERIFIED customer: items, total_usd, status, delivered_at (ISO 8601 UTC) "
                        "and refunded_usd. Use it to check what can still be refunded. Not for searching orders."),
        "input_schema": {"type": "object", "properties": {"order_id": {"type": "string"}},
                         "required": ["order_id"], "additionalProperties": False},
    },
    {
        "name": "process_refund",
        "description": ("Refund money for an order of the verified customer. amount_usd must not exceed the order's "
                        f"total minus refunded_usd. Refunds above ${REFUND_LIMIT:.0f} are not allowed here: use "
                        "escalate_to_human instead. Returns refund_id."),
        "input_schema": {"type": "object", "properties": {
            "order_id": {"type": "string"}, "amount_usd": {"type": "number", "exclusiveMinimum": 0},
            "reason": {"type": "string", "enum": ["damaged", "not_received", "wrong_item", "changed_mind", "other"]}},
            "required": ["order_id", "amount_usd", "reason"], "additionalProperties": False},
    },
    {
        "name": "escalate_to_human",
        "description": ("Hand the case to a human agent. Use when: the customer asks for a human, a policy limit "
                        "blocks the request, or you cannot resolve it with the other tools. The human will NOT see "
                        "this conversation, so the summary fields must be self-contained."),
        "input_schema": {"type": "object", "properties": {
            "customer_id": {"type": ["string", "null"]},
            "order_id": {"type": ["string", "null"]},
            "issue": {"type": "string", "description": "One sentence: what the customer wants"},
            "amount_usd": {"type": ["number", "null"]},
            "actions_taken": {"type": "array", "items": {"type": "string"}},
            "reason": {"type": "string", "enum": ["customer_request", "policy_limit", "cannot_resolve", "other"]},
            "recommended_action": {"type": "string"}},
            "required": ["customer_id", "order_id", "issue", "amount_usd", "actions_taken", "reason",
                         "recommended_action"], "additionalProperties": False},
    },
]


@dataclass
class Session:
    """Server-side state for ONE conversation. Hooks trust this, never what the model claims."""
    verified_customer: str | None = None
    refunds: list[dict] = field(default_factory=list)
    handoffs: list[dict] = field(default_factory=list)
    orders: dict = field(default_factory=lambda: copy.deepcopy(ORDERS))


def err(category: str, message: str, retryable: bool) -> dict:
    """Structured error the model can act on (objective 2.2)."""
    return {"error": category, "message": message, "retryable": retryable}


# ---------------------------------------------------------------- hooks
def pre_tool(name: str, args: dict, s: Session) -> dict | None:
    """Runs BEFORE a tool. Return an error dict to block the call, None to allow it."""
    if name in ("lookup_order", "process_refund") and s.verified_customer is None:
        return err("prerequisite", "Customer is not verified. Ask for their email and an order ID, then call "
                   "verify_customer.", retryable=True)
    if name in ("lookup_order", "process_refund"):
        order = s.orders.get(args["order_id"])
        if order is None or order["customer_id"] != s.verified_customer:
            # same message for "missing" and "someone else's" -> no information leak
            return err("not_found", f"No order {args['order_id']} on this customer's account. Ask the customer to "
                       "check the ID.", retryable=False)
    if name == "process_refund" and s.orders[args["order_id"]]["refunded"] + args["amount_usd"] > REFUND_LIMIT:
        # cumulative per order, so the limit cannot be bypassed by splitting one refund into several
        return err("policy", f"Refunds above ${REFUND_LIMIT:.0f} need a human. Do not retry or split the amount; "
                   "call escalate_to_human with reason 'policy_limit'.", retryable=False)
    return None


def post_tool(name: str, result: dict) -> dict:
    """Runs AFTER a tool: normalise legacy formats so the model always sees one format."""
    if "delivered_at" in result:
        v = result["delivered_at"]
        if isinstance(v, (int, float)):
            result["delivered_at"] = datetime.fromtimestamp(v, tz=timezone.utc).isoformat()
        elif isinstance(v, str) and "/" in v:
            result["delivered_at"] = datetime.strptime(v, "%m/%d/%Y").replace(tzinfo=timezone.utc).isoformat()
    if "status" in result:
        result["status"] = STATUS_CODES.get(result["status"], result["status"])
    return result


# ---------------------------------------------------------------- tool implementations
def execute(name: str, args: dict, s: Session) -> dict:
    if name == "verify_customer":
        cid = next((c for c, v in CUSTOMERS.items() if v["email"].lower() == args["email"].strip().lower()), None)
        order = s.orders.get(args["order_id"])
        if cid and order and order["customer_id"] == cid:
            s.verified_customer = cid
            return {"verified": True, "customer_id": cid, "name": CUSTOMERS[cid]["name"]}
        return {"verified": False, "message": "Email and order ID do not match. Ask the customer to re-check both."}
    if name == "lookup_order":
        o = s.orders[args["order_id"]]
        return {"order_id": args["order_id"], "items": o["items"], "total_usd": o["total"], "status": o["status"],
                "delivered_at": o["delivered"], "refunded_usd": o["refunded"]}
    if name == "process_refund":
        o = s.orders[args["order_id"]]
        remaining = round(o["total"] - o["refunded"], 2)
        if args["amount_usd"] > remaining:
            return err("validation", f"Only ${remaining:.2f} can still be refunded on {args['order_id']}.",
                       retryable=True)
        o["refunded"] = round(o["refunded"] + args["amount_usd"], 2)
        refund = {"refund_id": f"R-{len(s.refunds) + 1:04d}", "order_id": args["order_id"],
                  "amount_usd": args["amount_usd"], "status": "processed"}
        s.refunds.append(refund)
        return refund
    if name == "escalate_to_human":
        ticket = {"ticket_id": f"H-{len(s.handoffs) + 1:04d}", **args}
        s.handoffs.append(ticket)
        return {"ticket_id": ticket["ticket_id"], "queue": "tier2", "expected_response": "within 4 business hours"}
    return err("unknown_tool", f"No tool named {name}.", retryable=False)


def run_tool(name: str, args: dict, s: Session) -> tuple[dict, bool]:
    """pre_tool -> execute -> post_tool. Returns (result, is_error)."""
    blocked = pre_tool(name, args, s)
    if blocked:
        return blocked, True
    try:
        result = execute(name, args, s)
    except Exception as e:                      # never crash the loop; tell the model what happened
        return err("internal", f"{type(e).__name__}: tool failed. Do not retry; escalate if needed.", False), True
    return post_tool(name, result), "error" in result
