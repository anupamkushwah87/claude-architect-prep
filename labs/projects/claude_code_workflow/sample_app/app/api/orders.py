"""Order handlers: (payload dict) -> (status_code, body dict)."""
from decimal import Decimal, InvalidOperation

from app import pricing


def quote_order(payload: dict) -> tuple[int, dict]:
    lines = payload.get("lines")
    if not isinstance(lines, list) or not lines:
        return 400, {"error": "lines must be a non-empty list", "field": "lines"}
    try:
        parsed = [(Decimal(str(l["unit_price"])), int(l["qty"])) for l in lines]
        percent = Decimal(str(payload.get("discount_percent", 0)))
        total = pricing.order_total(parsed, percent)
    except (KeyError, ValueError, InvalidOperation) as e:
        return 400, {"error": f"invalid line or discount: {e}", "field": "lines"}
    return 200, {"total": str(total), "currency": pricing.CURRENCY, "display": pricing.format_price(total)}


def legacy_quick_quote(payload: dict) -> tuple[int, dict]:
    """Old endpoint kept for a mobile client; float maths via the deprecated wrapper."""
    amount = pricing.discount(float(payload.get("amount", 0)), float(payload.get("discount_percent", 0)))
    return 200, {"total": round(amount, 2), "currency": "USD"}
