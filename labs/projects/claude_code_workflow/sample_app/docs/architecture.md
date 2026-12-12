# Architecture

```
app/api/orders.py   HTTP-shaped handlers (pure functions here; the web framework is out of scope)
      │ calls
app/pricing.py      Decimal money maths: apply_discount, order_total, format_price
app/reports.py      Daily revenue summary (uses the legacy `discount` wrapper — candidate for clean-up)
db/migrations/      Numbered SQL files; each has an `-- up:` and a `-- down:` section
```

Known technical debt (good Plan Mode exercises):
1. `pricing.discount()` is a deprecated wrapper around `apply_discount()`; two modules still call it.
2. The string `"USD"` is hard-coded in more than one place although `CURRENCY` exists.
