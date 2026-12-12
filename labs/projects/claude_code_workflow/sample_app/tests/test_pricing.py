from decimal import Decimal

import pytest

from app import pricing


@pytest.mark.parametrize("price,percent,expected", [
    ("100", "10", "90"), ("19.99", "0", "19.99"), ("50", "100", "0"), ("0.10", "50", "0.05")])
def test_apply_discount(price, percent, expected):
    # Arrange / Act
    result = pricing.apply_discount(Decimal(price), Decimal(percent))
    # Assert
    assert result == Decimal(expected)


@pytest.mark.parametrize("percent", ["-1", "100.01"])
def test_apply_discount_rejects_out_of_range(percent):
    with pytest.raises(ValueError):
        pricing.apply_discount(Decimal("10"), Decimal(percent))


def test_order_total_rounds_half_up_once():
    lines = [(Decimal("0.333"), 3), (Decimal("1.005"), 1)]
    assert pricing.order_total(lines) == Decimal("2.00")


def test_deprecated_wrapper_still_works_but_warns():
    with pytest.warns(DeprecationWarning):
        assert pricing.discount(100.0, 25.0) == 75.0
