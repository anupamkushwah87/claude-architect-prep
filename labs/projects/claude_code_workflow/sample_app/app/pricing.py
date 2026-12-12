"""All money maths for the service. Money is Decimal; rounding happens at the edge."""
from __future__ import annotations

import warnings
from decimal import ROUND_HALF_UP, Decimal

CURRENCY = "USD"
CENT = Decimal("0.01")


def apply_discount(price: Decimal, percent: Decimal) -> Decimal:
    """Return price reduced by `percent` (0-100). Raises ValueError outside that range."""
    if not Decimal(0) <= percent <= Decimal(100):
        raise ValueError(f"percent must be between 0 and 100, got {percent}")
    return price * (Decimal(100) - percent) / Decimal(100)


def discount(price: float, percent: float) -> float:
    """Deprecated: float-based wrapper kept for old callers. Use apply_discount()."""
    warnings.warn("pricing.discount is deprecated; use apply_discount", DeprecationWarning, stacklevel=2)
    return float(apply_discount(Decimal(str(price)), Decimal(str(percent))))


def order_total(lines: list[tuple[Decimal, int]], percent: Decimal = Decimal(0)) -> Decimal:
    """Sum of unit_price * qty, then the order-level discount, rounded to cents."""
    subtotal = sum((price * qty for price, qty in lines), Decimal(0))
    return apply_discount(subtotal, percent).quantize(CENT, rounding=ROUND_HALF_UP)


def format_price(amount: Decimal) -> str:
    return f"{amount.quantize(CENT, rounding=ROUND_HALF_UP)} USD"
