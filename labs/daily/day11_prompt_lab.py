"""Day 11 lab — weak vs strong classification prompts, measured.

Run:  python labs/daily/day11_prompt_lab.py            (real model; 48 small calls)
      python labs/daily/day11_prompt_lab.py --offline  (SIMULATION — see note)

Both prompts classify 24 labelled support tickets into one category via structured outputs
(an enum schema), then we compute precision and recall per category.

Offline note: the scripted classifier only *simulates* typical failure modes of a vague prompt
(over-calling "outage" when users say "urgent" or "not working"; mixing billing and account).
Offline numbers illustrate the method; only online numbers measure a real model.
"""
import sys
from collections import Counter
from enum import Enum
from pathlib import Path

from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.lab import MODEL, banner, get_client, last_user_text  # noqa: E402


class Category(str, Enum):
    billing = "billing"
    bug = "bug"
    account = "account"
    outage = "outage"
    feature_request = "feature_request"


class Label(BaseModel):
    category: Category


TICKETS = [
    ("I was charged twice this month, please refund one payment", "billing"),
    ("URGENT: the export button throws an error for CSV files", "bug"),
    ("Nobody on our team can log in, the whole site is down", "outage"),
    ("Can you add dark mode?", "feature_request"),
    ("How do I change the email on my account?", "account"),
    ("Invoice shows the wrong VAT number", "billing"),
    ("Dashboard charts not working since the update, only for me", "bug"),
    ("API returns 503 for every request across all our services", "outage"),
    ("Please delete my account and data", "account"),
    ("It would be great to schedule reports weekly", "feature_request"),
    ("Upgrade to Pro but keep my old billing date?", "billing"),
    ("Password reset email never arrives", "account"),
    ("urgent!! search results are in the wrong order", "bug"),
    ("Status page says operational but no one can load the app", "outage"),
    ("Need an SSO integration with Okta", "feature_request"),
    ("My card expired, how do I update payment details?", "billing"),
    ("Two-factor codes rejected after I changed phones", "account"),
    ("PDF preview not working on Safari", "bug"),
    ("Refund for the annual plan I cancelled yesterday", "billing"),
    ("Every customer of ours reports timeouts right now", "outage"),
    ("Add an API endpoint for bulk user import", "feature_request"),
    ("Rename my workspace and transfer ownership", "account"),
    ("Clicking save loses my changes in the editor", "bug"),
    ("Please support exporting to Excel", "feature_request"),
]

WEAK = "Classify the support ticket."
STRONG = """Classify the support ticket into exactly one category.

Definitions:
- outage: the service is unavailable or failing for MANY users/systems at once ("site down", "everyone", "all requests").
  A single user's broken feature is NOT an outage, even if they write "urgent".
- bug: a specific feature behaves incorrectly for the user (errors, wrong results, data loss in one feature).
- billing: charges, refunds, invoices, payment methods, plan prices.
- account: login, password, 2FA, profile/email changes, deletion, ownership.
- feature_request: asks for something that does not exist yet.
Urgency words do not change the category. If unsure between bug and outage, choose bug."""


def simulated(kw):                                     # offline stand-in for the model
    t = last_user_text(kw).lower()
    strong = "Definitions:" in kw.get("system", "")
    if strong:
        if any(w in t for w in ("down", "every", "all our", "no one", "nobody", "across all")):
            return {"category": "outage"}
        if any(w in t for w in ("add ", "support ", "would be great", "need an", "can you add")):
            return {"category": "feature_request"}
        if any(w in t for w in ("charged", "invoice", "refund", "card", "billing", "pro ")):
            return {"category": "billing"}
        if any(w in t for w in ("log in", "password", "two-factor", "account", "rename", "email on")):
            return {"category": "account"}
        return {"category": "bug"}
    if any(w in t for w in ("urgent", "not working", "down", "error", "timeouts", "503")):
        return {"category": "outage"}
    if any(w in t for w in ("account", "card", "payment", "charged")):
        return {"category": "account"}
    if any(w in t for w in ("add", "support", "would be")):
        return {"category": "feature_request"}
    if "refund" in t or "invoice" in t:
        return {"category": "billing"}
    return {"category": "bug"}


client = get_client(simulated)


def classify(system: str, ticket: str) -> str:
    r = client.messages.parse(model=MODEL, max_tokens=200, output_format=Label, system=system,
                              messages=[{"role": "user", "content": f"<ticket>{ticket}</ticket>"}])
    return r.parsed_output.category.value


def evaluate(system: str) -> dict:
    preds = [(classify(system, t), gold) for t, gold in TICKETS]
    report = {}
    for c in Category:
        tp = sum(p == c.value and g == c.value for p, g in preds)
        fp = sum(p == c.value and g != c.value for p, g in preds)
        fn = sum(p != c.value and g == c.value for p, g in preds)
        report[c.value] = (tp / (tp + fp) if tp + fp else 0.0, tp / (tp + fn) if tp + fn else 0.0)
    report["_accuracy"] = sum(p == g for p, g in preds) / len(preds)
    report["_predicted"] = Counter(p for p, _ in preds)
    return report


def show(name: str, r: dict) -> None:
    banner(f"{name} prompt — accuracy {r['_accuracy']:.0%}")
    print(f"{'category':16s} precision  recall")
    for c in Category:
        p, rec = r[c.value]
        print(f"{c.value:16s} {p:9.0%} {rec:7.0%}")
    print("predicted counts:", dict(r["_predicted"]))


if __name__ == "__main__":
    weak, strong = evaluate(WEAK), evaluate(STRONG)
    show("WEAK", weak)
    show("STRONG (explicit criteria)", strong)
    print(f"\noutage precision: weak {weak['outage'][0]:.0%} -> strong {strong['outage'][0]:.0%}")
    if "--offline" in sys.argv:
        print("(offline numbers come from a scripted simulation — run online to measure a real model)")
