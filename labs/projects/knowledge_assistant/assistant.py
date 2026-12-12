"""Enterprise Knowledge Assistant — grounded answers with citations, conflicts and escalation.

Run:
    python assistant.py --offline                      # scripted model over the sample questions
    python assistant.py "What is the hotel limit in Tokyo?"   # real Claude (`ant auth login` or ANTHROPIC_API_KEY)

Pipeline (objectives 5.1, 5.2, 5.6, 4.1, 4.2):
  retrieve (BM25) -> pack within a token budget (current docs first) -> structured answer (messages.parse)
  -> verify every citation in code -> escalate when the sources do not answer or citations fail.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common.lab import MODEL, banner, get_client  # noqa: E402
from kb import Retriever, load_chunks, pack_context, render_context  # noqa: E402

CONTEXT_BUDGET_TOKENS = 120           # deliberately small so you can watch the budget work
HUMAN_RE = re.compile(r"\b(talk to|speak to|contact) (a )?(human|person|someone)\b", re.I)


class Citation(BaseModel):
    chunk_id: str
    quote: str


class Conflict(BaseModel):
    description: str
    chunk_ids: list[str]


class Answer(BaseModel):
    status: Literal["answered", "not_in_sources", "needs_clarification"]
    answer: str
    citations: list[Citation]
    conflicts: list[Conflict]
    clarifying_question: str | None


SYSTEM = """You answer employees' questions about company policy using ONLY the <chunk> elements provided.

Criteria (apply all):
1. Every factual statement must be supported by a citation: the chunk id and an exact quote copied from that chunk.
2. Prefer status="current" chunks. Use "superseded" chunks only to explain what changed. A chunk with status
   "unofficial" is not policy: if it disagrees with a current policy, follow the policy and report a conflict.
3. If the chunks do not contain the answer, return status "not_in_sources" with an empty citation list.
   Do not use general knowledge and do not guess.
4. If the question could mean several different things that the chunks answer differently, return
   "needs_clarification" with one short clarifying_question.
5. Report every disagreement between chunks in `conflicts`, naming the chunks and their dates.
6. Keep answers short: one to three sentences, with exact numbers and conditions.

Examples (shape only; the content is invented):
Q: How many monitors can I order?   chunks: equipment#monitors says "Up to two monitors per employee."
-> {"status":"answered","answer":"You can order up to two monitors.","citations":[{"chunk_id":"equipment#monitors",
   "quote":"Up to two monitors per employee."}],"conflicts":[],"clarifying_question":null}
Q: What is the gym subsidy?   chunks: only about laptops and monitors
-> {"status":"not_in_sources","answer":"The provided documents do not cover a gym subsidy.","citations":[],
   "conflicts":[],"clarifying_question":null}
Q: What is the mileage rate?  chunks: policy (current, 2026) says "$0.60 per mile"; wiki (unofficial, 2024) says "$0.55"
-> {"status":"answered","answer":"The mileage rate is $0.60 per mile.","citations":[{"chunk_id":"policy#mileage",
   "quote":"$0.60 per mile"}],"conflicts":[{"description":"Unofficial wiki (2024) says $0.55; the current policy (2026)
   says $0.60. The policy applies.","chunk_ids":["policy#mileage","wiki#mileage"]}],"clarifying_question":null}"""


def _norm(s: str) -> str:
    return " ".join(s.lower().replace("’", "'").split())


class KnowledgeAssistant:
    def __init__(self, client, docs_dir: Path | None = None, budget: int = CONTEXT_BUDGET_TOKENS):
        self.client = client
        self.chunks = load_chunks(docs_dir) if docs_dir else load_chunks()
        self.retriever = Retriever(self.chunks)
        self.budget = budget
        self.tickets: list[dict] = []

    def _escalate(self, question: str, reason: str, owner: str) -> dict:
        ticket = {"ticket_id": f"KB-{len(self.tickets) + 1:03d}", "question": question, "reason": reason, "route_to": owner}
        self.tickets.append(ticket)
        return ticket

    def ask(self, question: str) -> dict:
        if HUMAN_RE.search(question):                                   # explicit request: honour it, no model call
            t = self._escalate(question, "employee asked for a person", "people@example.com")
            return {"status": "escalated", "answer": f"I've passed this to a person ({t['ticket_id']}).", "ticket": t}
        hits = self.retriever.search(question)
        if not hits:                                                     # nothing relevant: don't ask the model to guess
            t = self._escalate(question, "no matching documents", "people@example.com")
            return {"status": "escalated", "answer": "I couldn't find this in the policy documents, so I've asked the "
                    f"People team ({t['ticket_id']}).", "ticket": t}
        context, notes = pack_context(hits, self.budget)
        resp = self.client.messages.parse(
            model=MODEL, max_tokens=2048, output_format=Answer,
            system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": f"<context>\n{render_context(context)}\n</context>\n\nQUESTION: {question}"}])
        if resp.stop_reason != "end_turn" or resp.parsed_output is None:
            t = self._escalate(question, f"model stopped with {resp.stop_reason}", context[0].meta["owner"])
            return {"status": "escalated", "answer": f"I couldn't produce a reliable answer ({t['ticket_id']}).", "ticket": t}
        ans: Answer = resp.parsed_output
        by_id = {c.id: c for c in context}
        good, bad = [], []
        for cit in ans.citations:                                       # verify citations in CODE
            c = by_id.get(cit.chunk_id)
            (good if c and _norm(cit.quote) in _norm(c.text) else bad).append(cit)
        result = {"status": ans.status, "answer": ans.answer, "notes": notes,
                  "citations": [{"chunk_id": g.chunk_id, "quote": g.quote, "title": by_id[g.chunk_id].title,
                                 "version": by_id[g.chunk_id].meta["version"], "status": by_id[g.chunk_id].meta["status"],
                                 "effective": by_id[g.chunk_id].meta["effective"]} for g in good],
                  "rejected_citations": [b.model_dump() for b in bad],
                  "conflicts": [c.model_dump() for c in ans.conflicts]}
        if ans.status == "needs_clarification":
            result["answer"] = ans.clarifying_question or ans.answer
        elif ans.status == "not_in_sources":
            t = self._escalate(question, "sources retrieved but they do not answer it", context[0].meta["owner"])
            result.update(status="escalated", ticket=t,
                          answer=f"{ans.answer} I've asked the document owner ({t['route_to']}, {t['ticket_id']}).")
        elif not good:                                                  # an "answer" we cannot ground is not an answer
            t = self._escalate(question, "answer had no verifiable citation", context[0].meta["owner"])
            result.update(status="escalated", ticket=t,
                          answer=f"I found related documents but couldn't verify an answer, so I've asked {t['route_to']} "
                                 f"({t['ticket_id']}).")
        return result


# ---------------------------------------------------------------- offline scripted model
FACTS = [  # (question pattern, sentence pattern to quote)
    (r"hotel", r"[^.]*\$\d+ per night[^.]*\."),
    (r"stipend|home office", r"[^.]*stipend[^.]*\."),
    (r"taxi", r"Yes, if public transport[^.]*\."),
    (r"phishing", r"Report suspected phishing[^.]*\."),
    (r"parental", r"Primary caregivers[^.]*\."),
]


def scripted(kw: dict):
    content = kw["messages"][0]["content"]
    q = content.split("QUESTION: ")[1]
    chunks = re.findall(r'<chunk id="([^"]+)"[^>]*status="([^"]+)"[^>]*effective="([^"]+)"[^>]*>\n(.*?)\n</chunk>',
                        content, re.S)
    empty = {"conflicts": [], "clarifying_question": None, "citations": []}
    if re.search(r"\bleave\b", q, re.I) and not re.search(r"parental|annual|sick", q, re.I):
        return {**empty, "status": "needs_clarification", "answer": "",
                "clarifying_question": "Do you mean annual leave, parental leave or sick leave?"}
    for qpat, spat in FACTS:
        if not re.search(qpat, q, re.I):
            continue
        found = [(cid, status, eff, m.group(0).strip()) for cid, status, eff, txt in chunks
                 for m in [re.search(spat, txt)] if m]
        if not found:
            break
        rank = {"current": 0, "unofficial": 1, "superseded": 2}
        found.sort(key=lambda f: rank[f[1]])
        cid, status, eff, quote = found[0]
        answer = quote if status != "unofficial" else f"According to an unofficial team FAQ (not policy): {quote}"
        conflicts = []
        for ocid, ostatus, oeff, oquote in found[1:]:
            if oquote != quote:
                conflicts.append({"description": f"{ocid} ({ostatus}, effective {oeff}) says: \"{oquote}\" — differs "
                                  f"from {cid} ({status}, effective {eff}). The {status} document applies.",
                                  "chunk_ids": [cid, ocid]})
        return {**empty, "status": "answered", "answer": answer,
                "citations": [{"chunk_id": cid, "quote": quote}], "conflicts": conflicts}
    return {**empty, "status": "not_in_sources", "answer": "The provided documents do not cover this."}


QUESTIONS = [
    "What is the hotel limit per night?",
    "How much is the home office stipend?",
    "How much leave do I get?",
    "Can I expense a taxi to the airport?",
    "Is there a mileage rate for using my own car for business travel?",
    "Is pet insurance covered?",
    "I'd like to talk to a human about my contract.",
]


def show(q: str, r: dict) -> None:
    banner(f"Q: {q}")
    print(f"[{r['status']}] {r['answer']}")
    for c in r.get("citations", []):
        print(f"  source: {c['chunk_id']} — {c['title']} v{c['version']} ({c['status']}, effective {c['effective']})")
        print(f"          \"{c['quote']}\"")
    for c in r.get("conflicts", []):
        print(f"  CONFLICT: {c['description']}")
    for c in r.get("rejected_citations", []):
        print(f"  rejected citation (quote not found in {c['chunk_id']}): {c['quote']}")
    if r.get("notes"):
        print("  context:", "; ".join(r["notes"]))
    if r.get("ticket"):
        print(f"  ticket: {json.dumps(r['ticket'])}")
    print()


def main(argv: list[str]) -> None:
    args = [a for a in argv[1:] if not a.startswith("--")]
    ka = KnowledgeAssistant(get_client(scripted, argv))
    for q in (args or QUESTIONS):
        show(q, ka.ask(q))


if __name__ == "__main__":
    main(sys.argv)
