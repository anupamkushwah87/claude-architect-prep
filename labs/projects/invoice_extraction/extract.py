"""Project 5 — invoice extraction with schema-guaranteed output, validation and retry-with-feedback.

Run:  python extract.py samples/invoice_002.txt --offline
      python extract.py samples/invoice_003.txt            (real model; `ant auth login` or ANTHROPIC_API_KEY)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.lab import MODEL, get_client  # noqa: E402

Conf = Literal["high", "medium", "low"]


class LineItem(BaseModel):
    description: str
    quantity: float
    unit_price: float
    line_total: float


class FieldConfidence(BaseModel):
    supplier_name: Conf
    invoice_number: Conf
    stated_total: Conf
    line_items: Conf


class Invoice(BaseModel):
    supplier_name: str
    invoice_number: str
    invoice_date: str = Field(description="ISO 8601 date, e.g. 2026-03-01")
    po_number: str | None = Field(description="Purchase order number; null if not printed on the invoice")
    currency: Literal["USD", "EUR", "GBP", "other"]
    currency_other: str | None = Field(description="Only when currency is 'other'; otherwise null")
    line_items: list[LineItem]
    stated_total: float = Field(description="Total exactly as printed on the invoice")
    conflict_detected: bool = Field(description="True only if the document itself is internally inconsistent")
    conflict_note: str | None = Field(description="Explain the inconsistency; null if none")
    confidence: FieldConfidence


SYSTEM = ("You extract supplier invoices for accounts payable. Copy values exactly as printed. Never invent values: "
          "use null when a field is absent. Dates as YYYY-MM-DD. If the printed total disagrees with the line items, "
          "do NOT change either value: set conflict_detected=true and explain in conflict_note. Give honest "
          "per-field confidence (high/medium/low).")
CRITICAL = ("supplier_name", "invoice_number", "stated_total", "line_items")


def business_errors(inv: dict) -> list[str]:
    errs = []
    calc = round(sum(li["line_total"] for li in inv["line_items"]), 2)
    if abs(calc - inv["stated_total"]) > 0.01 and not inv.get("conflict_detected"):
        errs.append(f"sum(line_total)={calc} != stated_total={inv['stated_total']}")
    for i, li in enumerate(inv["line_items"]):
        if li["quantity"] <= 0:
            errs.append(f"line_items[{i}].quantity must be > 0 (got {li['quantity']})")
        if abs(li["quantity"] * li["unit_price"] - li["line_total"]) > 0.01:
            errs.append(f"line_items[{i}]: quantity {li['quantity']} * unit_price {li['unit_price']} "
                        f"!= line_total {li['line_total']}; re-read this row")
    if inv["currency"] == "other" and not inv.get("currency_other"):
        errs.append("currency is 'other' but currency_other is null")
    return errs


def route(inv: dict) -> str:
    if inv.get("conflict_detected"):
        return "human_review"
    if any(inv["confidence"][f] != "high" for f in CRITICAL):
        return "human_review"
    return "straight_through"


def extract_with_retry(client, doc: str, max_retries: int = 2) -> dict:
    messages = [{"role": "user", "content": f"<invoice>\n{doc}\n</invoice>\nExtract the invoice."}]
    errors: list[str] = []
    for attempt in range(1, max_retries + 2):
        resp = client.messages.parse(model=MODEL, max_tokens=8000, system=SYSTEM, messages=messages,
                                     output_config={"effort": "low"}, output_format=Invoice)
        if resp.stop_reason != "end_turn" or resp.parsed_output is None:      # refusal / max_tokens
            return {"status": "needs_human_review", "reason": f"stop_reason={resp.stop_reason}", "attempts": attempt}
        data = resp.parsed_output.model_dump()
        errors = business_errors(data)
        if not errors:
            return {"status": "ok", "route": route(data), "data": data, "attempts": attempt}
        print(f"  attempt {attempt} failed validation: {errors}")
        messages += [{"role": "assistant", "content": next(b.text for b in resp.content if b.type == "text")},
                     {"role": "user", "content": "Validation failed:\n- " + "\n- ".join(errors) +
                      "\nRe-read the document and correct only these problems. If the invoice itself is "
                      "inconsistent, set conflict_detected=true and explain in conflict_note."}]
    return {"status": "needs_human_review", "route": "human_review", "data": data, "errors": errors, "attempts": attempt}


# ---------------- offline script: what a model might return per sample/attempt ----------------
HIGH = {"supplier_name": "high", "invoice_number": "high", "stated_total": "high", "line_items": "high"}
SCRIPTED = {
    "INV-1001": [dict(supplier_name="ACME OFFICE SUPPLY LTD", invoice_number="INV-1001", invoice_date="2026-11-03",
                      po_number="PO-77812", currency="USD", currency_other=None, stated_total=423.0,
                      line_items=[dict(description="Printer paper A4 box", quantity=10, unit_price=24.5, line_total=245.0),
                                  dict(description="Toner cartridge K", quantity=2, unit_price=89.0, line_total=178.0)],
                      conflict_detected=False, conflict_note=None, confidence=HIGH)],
    "INV-2044": [dict(supplier_name="BRIGHTSPARK ELECTRICAL", invoice_number="INV-2044", invoice_date="2026-11-10",
                      po_number=None, currency="EUR", currency_other=None, stated_total=512.0,
                      line_items=[dict(description="LED panel 60x60", quantity=6, unit_price=42.0, line_total=252.0),
                                  dict(description="Installation (hours)", quantity=4, unit_price=65.0, line_total=260.0)],
                      conflict_detected=False, conflict_note=None, confidence=HIGH)],
    "INV-3310": [dict(supplier_name="CLOUDNEST HOSTING", invoice_number="INV-3310", invoice_date="2026-11-15",
                      po_number="PO-90021", currency="USD", currency_other=None, stated_total=360.0,
                      line_items=[dict(description="Managed DB (monthly)", quantity=3, unit_price=150.0, line_total=300.0),
                                  dict(description="Backup storage TB", quantity=5, unit_price=12.0, line_total=60.0)],
                      conflict_detected=False, conflict_note=None, confidence={**HIGH, "line_items": "medium"})],
    "INV-4402": [dict(supplier_name="METRO CATERING CO", invoice_number="INV-4402", invoice_date="2026-11-20",
                      po_number="PO-55120", currency="USD", currency_other=None, stated_total=1250.0,
                      line_items=[dict(description="Lunch buffet (pax)", quantity=40, unit_price=25.0, line_total=1000.0),
                                  dict(description="Coffee service", quantity=1, unit_price=205.0, line_total=205.0)],
                      conflict_detected=False, conflict_note=None, confidence=HIGH)],
}
# retries: 003 fixes the misread quantity; 004 keeps both values and reports the conflict
SCRIPTED["INV-3310"].append({**SCRIPTED["INV-3310"][0], "confidence": HIGH, "line_items": [
    dict(description="Managed DB (monthly)", quantity=2, unit_price=150.0, line_total=300.0),
    dict(description="Backup storage TB", quantity=5, unit_price=12.0, line_total=60.0)]})
SCRIPTED["INV-4402"].append({**SCRIPTED["INV-4402"][0], "conflict_detected": True,
                             "conflict_note": "Printed total 1,250.00 but line items sum to 1,205.00",
                             "confidence": {**HIGH, "stated_total": "medium"}})


def script(kw):
    doc = kw["messages"][0]["content"]
    inv_no = next(k for k in SCRIPTED if k in doc)
    attempt = sum(1 for m in kw["messages"] if m["role"] == "assistant")
    versions = SCRIPTED[inv_no]
    return versions[min(attempt, len(versions) - 1)]


def main(argv: list[str]) -> None:
    files = [a for a in argv[1:] if not a.startswith("--")] or sorted(str(p) for p in Path(__file__).parent.glob("samples/*.txt"))
    client = get_client(script, argv)
    for f in files:
        print(f"== {f}")
        result = extract_with_retry(client, Path(f).read_text(encoding="utf-8"))
        print(json.dumps({k: v for k, v in result.items() if k != "data"}))
        print(json.dumps(result.get("data"), indent=1))


if __name__ == "__main__":
    main(sys.argv)
