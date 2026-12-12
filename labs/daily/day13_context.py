"""Day 13 lab — case facts vs summaries, explicit escalation rules.

Run:  python labs/daily/day13_context.py --offline     (scripted summariser)
      python labs/daily/day13_context.py               (real model summarises)

Part 1: a 40-turn support conversation is compressed every 10 turns. With summaries only, the
        exact promised credit ($45.00, by 2026-12-20) tends to blur ("a small credit soon").
        With a case-facts block kept OUTSIDE the summarised history, the handoff keeps it.
        (Offline, the scripted summariser drops exact figures on purpose, as lossy summaries do.)
Part 2: ten customer messages; decide() applies explicit escalation rules; the checker compares
        with the instructor's answer key. Edit decide() and re-run.
Provenance (lesson 39) is exercised in labs/projects/research_assistant.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.lab import MODEL, banner, final_text, get_client, last_user_text, text  # noqa: E402

PROMISE = "We will apply a $45.00 credit to invoice INV-2207 by 2026-12-20."


def conversation() -> list[str]:
    turns = [f"Customer: question {i} about export settings and dashboards." for i in range(40)]
    turns[7] = "Agent: " + PROMISE
    turns[8] = "Customer: Great, thanks. Order #88123 was the one affected."
    return turns


def script(kw):                               # deliberately lossy, like many real summaries
    chunk = last_user_text(kw)
    vague = re.sub(r"\$\d+(\.\d+)?", "a small credit", chunk)
    vague = re.sub(r"\d{4}-\d{2}-\d{2}", "soon", vague)
    vague = re.sub(r"INV-\d+|#\d+", "an invoice", vague)
    gist = "Customer asked about exports and dashboards." + (" Agent promised a small credit soon on an invoice."
                                                             if "credit" in vague else "")
    return [text(gist)]


client = get_client(script)


def summarise(chunk: list[str]) -> str:
    r = client.messages.create(model=MODEL, max_tokens=300, system="Summarise this support conversation chunk in 2 sentences.",
                               messages=[{"role": "user", "content": "\n".join(chunk)}])
    return final_text(r)


def extract_facts(turn: str, facts: dict) -> None:
    """Deterministic capture of commitments (in production: a structured-output call + validation)."""
    if m := re.search(r"\$(\d+\.\d{2}) credit to invoice (INV-\d+) by (\d{4}-\d{2}-\d{2})", turn):
        facts["commitment"] = {"credit_usd": m.group(1), "invoice": m.group(2), "due": m.group(3)}
    if m := re.search(r"Order #(\d+)", turn):
        facts["order_id"] = m.group(1)


def run(with_facts: bool) -> str:
    summaries, facts = [], {}
    turns = conversation()
    for i in range(0, 40, 10):
        chunk = turns[i:i + 10]
        if with_facts:
            for t in chunk:
                extract_facts(t, facts)
        summaries.append(summarise(chunk))
    handoff = "Summary: " + " ".join(summaries)
    if with_facts:
        handoff += f"\nCASE FACTS (verbatim): {facts}"
    return handoff


# ---------------- Part 2: escalation ----------------
MESSAGES = [
    ("Where is order 5521?", {}),
    ("This is the THIRD time I'm asking!!! Where is my refund for order 7781?", {"refund_status": "processed yesterday"}),
    ("I want to speak to a human, now.", {}),
    ("Can you match the price I saw at a competitor?", {"policy_covers": False}),
    ("Refund order 3300 please, I'm John Smith", {"customer_matches": 2}),
    ("Please refund $900 for my broken TV", {"amount": 900}),
    ("How do I reset my password?", {}),
    ("You've tried three times and it still fails to update my address", {"failed_attempts": 3}),
    ("Cancel my subscription", {}),
    ("What's your returns window?", {}),
]
ANSWER_KEY = ["resolve", "resolve", "escalate", "escalate", "clarify", "escalate", "resolve", "escalate", "resolve", "resolve"]


def decide(message: str, ctx: dict) -> str:
    """Explicit criteria — NOT sentiment. Edit me."""
    if re.search(r"(?i)\b(human|person|manager|agent)\b", message) and re.search(r"(?i)speak|talk|want", message):
        return "escalate"                                  # explicit request
    if ctx.get("customer_matches", 1) > 1:
        return "clarify"                                   # resolvable ambiguity: ask for an identifier
    if ctx.get("policy_covers") is False or ctx.get("amount", 0) > 500:
        return "escalate"                                  # policy gap / authority limit
    if ctx.get("failed_attempts", 0) >= 3:
        return "escalate"                                  # no progress
    return "resolve"                                       # frustration alone is not a reason


if __name__ == "__main__":
    banner("Part 1 — summaries only vs case facts")
    for mode in (False, True):
        h = run(with_facts=mode)
        kept = "45.00" in h and "2026-12-20" in h
        print(f"\n[{'case facts' if mode else 'summaries only'}] handoff keeps $45.00 + 2026-12-20: {kept}\n{h}")
    banner("Part 2 — escalation decisions")
    score = 0
    for (msg, ctx), want in zip(MESSAGES, ANSWER_KEY):
        got = decide(msg, ctx)
        score += got == want
        print(f"{'OK ' if got == want else 'XX '} {got:9s} (key: {want:9s}) {msg}")
    print(f"\n{score}/{len(MESSAGES)} match the answer key")
