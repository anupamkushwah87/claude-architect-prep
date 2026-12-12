import pytest

from app.api.orders import legacy_quick_quote, quote_order
from app.reports import daily_revenue


def test_quote_order_ok():
    status, body = quote_order({"lines": [{"unit_price": "19.99", "qty": 2}], "discount_percent": 10})
    assert status == 200 and body["total"] == "35.98" and body["display"] == "35.98 USD"


@pytest.mark.parametrize("payload,field", [({}, "lines"), ({"lines": [{"qty": 1}]}, "lines"),
                                           ({"lines": [{"unit_price": "1", "qty": 1}], "discount_percent": 150}, "lines")])
def test_quote_order_validation(payload, field):
    status, body = quote_order(payload)
    assert status == 400 and body["field"] == field


def test_legacy_quote_and_report_use_deprecated_wrapper():
    with pytest.warns(DeprecationWarning):
        assert legacy_quick_quote({"amount": 80, "discount_percent": 25})[1]["total"] == 60.0
    with pytest.warns(DeprecationWarning):
        assert daily_revenue([{"amount": 10.0}, {"amount": 20.0, "discount_percent": 50}])["revenue"] == 20.0
