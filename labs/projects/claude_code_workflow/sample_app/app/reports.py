"""Daily revenue summary."""
from app import pricing


def daily_revenue(orders: list[dict]) -> dict:
    total = sum(pricing.discount(o["amount"], o.get("discount_percent", 0)) for o in orders)
    return {"orders": len(orders), "revenue": round(total, 2), "currency": "USD"}
