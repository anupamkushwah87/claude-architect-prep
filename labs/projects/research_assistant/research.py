"""Multi-Agent Research Assistant — coordinator + parallel subagents with provenance.

Run:
    python research.py --offline          # scripted models, writes report.md
    python research.py                    # real Claude (credentials: `ant auth login` or ANTHROPIC_API_KEY)
    python research.py "your question"    # online; the local corpus only knows about Norland smart meters

Flow (objectives 1.2, 1.3, 1.6, 5.3, 5.6):
  1. plan        coordinator -> Plan (structured output)
  2. delegate    one subagent per sub-question, in PARALLEL, each with its own fresh context and tools
  3. errors      transient errors retried inside the tool layer; permission errors reported, never retried
  4. gap check   sub-questions with no evidence are re-delegated once with new search terms
  5. conflicts   detected in CODE (same metric, different values) and explained, not averaged away
  6. synthesis   model writes sentences that cite claim IDs; code drops any citation it cannot verify
  7. report      report.md with a claim table, a conflicts section with dates, coverage gaps and sources
"""
from __future__ import annotations

import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common.lab import MODEL, get_client, text, tool_call  # noqa: E402
from corpus import DOCS, KEYWORDS  # noqa: E402

QUESTION = "How widespread are smart meters in Norland, what stops people adopting them, and do they save money?"
SUBAGENT_MAX_TURNS = 6


# ---------------------------------------------------------------- structured outputs
class SubQuestion(BaseModel):
    id: str
    question: str
    search_hints: list[str]


class Plan(BaseModel):
    subquestions: list[SubQuestion]


class Hints(BaseModel):
    search_hints: list[str]


class Sentence(BaseModel):
    text: str
    claim_ids: list[str]


class ConflictNote(BaseModel):
    metric: str
    explanation: str


class Synthesis(BaseModel):
    summary: list[Sentence]
    conflict_notes: list[ConflictNote]


# ---------------------------------------------------------------- subagent tools
CLAIM_SCHEMA = {"type": "object", "properties": {
    "statement": {"type": "string"}, "metric": {"type": "string", "description": "snake_case name of what is measured"},
    "value": {"type": "string"}, "as_of": {"type": "string", "description": "period the value refers to"},
    "source_id": {"type": "string"}, "quote": {"type": "string", "description": "exact words from the document"}},
    "required": ["statement", "metric", "value", "as_of", "source_id", "quote"], "additionalProperties": False}

SUBAGENT_TOOLS = [
    {"name": "search_documents",
     "description": "Keyword search over the research library. Returns up to 5 {doc_id, title, publisher, published}. "
                    "An empty list means no match: try different words, do not invent sources.",
     "input_schema": {"type": "object", "properties": {"query": {"type": "string"}},
                      "required": ["query"], "additionalProperties": False}},
    {"name": "fetch_document",
     "description": "Full text of one document by doc_id. Errors are structured: category 'permission' means you "
                    "cannot access it (do not retry, report it); 'timeout' means it was retried and still failed.",
     "input_schema": {"type": "object", "properties": {"doc_id": {"type": "string"}},
                      "required": ["doc_id"], "additionalProperties": False}},
    {"name": "report_findings", "strict": True,
     "description": "Call exactly once, at the end, to return your findings to the coordinator. Every claim must "
                    "come from a document you fetched, with an exact quote. Report access errors in 'errors'.",
     "input_schema": {"type": "object", "properties": {
         "claims": {"type": "array", "items": CLAIM_SCHEMA},
         "errors": {"type": "array", "items": {"type": "object", "properties": {
             "source_id": {"type": "string"}, "category": {"type": "string"}, "message": {"type": "string"}},
             "required": ["source_id", "category", "message"], "additionalProperties": False}},
         "coverage_note": {"type": "string"}},
         "required": ["claims", "errors", "coverage_note"], "additionalProperties": False}},
]


class ToolBox:
    """Per-subagent tool layer. Handles transient failures locally (one retry) so only unresolvable errors
    reach the model, and remembers what was actually fetched for provenance checks."""

    def __init__(self):
        self.fetched: set[str] = set()
        self.log: list[str] = []
        self._flaky_failed: set[str] = set()

    def search_documents(self, query: str) -> dict:
        words = set(re.findall(r"[a-z-]+", query.lower()))
        scored = sorted(((len(words & set(KEYWORDS[d].split())), d) for d in KEYWORDS), reverse=True)
        hits = [d for score, d in scored if score >= 2 or (score == 1 and len(words) == 1)][:5]
        return {"results": [{"doc_id": d, "title": DOCS[d]["title"], "publisher": DOCS[d]["publisher"],
                             "published": DOCS[d]["published"]} for d in sorted(hits)]}

    def _raw_fetch(self, doc_id: str) -> dict:
        doc = DOCS.get(doc_id)
        if doc is None:
            return {"error": "not_found", "message": f"No document {doc_id}.", "retryable": False}
        if doc.get("restricted"):
            return {"error": "permission", "message": f"{doc_id} requires a subscription we do not have.",
                    "retryable": False}
        if doc.get("flaky") and doc_id not in self._flaky_failed:
            self._flaky_failed.add(doc_id)
            raise TimeoutError(f"{doc_id} timed out")
        return {"doc_id": doc_id, "published": doc["published"], "type": doc["type"], "text": doc["text"].strip()}

    def fetch_document(self, doc_id: str) -> dict:
        for attempt in (1, 2):
            try:
                result = self._raw_fetch(doc_id)
                break
            except TimeoutError:
                self.log.append(f"timeout on {doc_id}, attempt {attempt}" + (" -> retrying" if attempt == 1 else ""))
                result = {"error": "timeout", "message": f"{doc_id} timed out twice.", "retryable": True}
        if "error" not in result:
            self.fetched.add(doc_id)
        return result


@dataclass
class SubResult:
    sq: SubQuestion
    claims: list[dict] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)
    rejected: list[dict] = field(default_factory=list)
    coverage_note: str = ""
    tool_log: list[str] = field(default_factory=list)
    status: str = "ok"


def _norm(s: str) -> str:
    return " ".join(s.lower().split())


def run_subagent(client, sq: SubQuestion) -> SubResult:
    """One subagent = one fresh conversation. It sees ONLY its brief, never the coordinator's history."""
    box, res = ToolBox(), SubResult(sq)
    brief = (f"You are a research subagent. Answer ONE sub-question using the library tools.\n"
             f"SUBQUESTION: {sq.question}\nSEARCH HINTS: {', '.join(sq.search_hints)}\n"
             "Search, fetch the relevant documents, then call report_findings once. Use only fetched documents; "
             "quote exactly; keep the 'as_of' period of each number. If nothing relevant exists, report no claims "
             "and say so in coverage_note.")
    messages = [{"role": "user", "content": brief}]
    report = None
    for _ in range(SUBAGENT_MAX_TURNS):
        resp = client.messages.create(model=MODEL, max_tokens=4096, tools=SUBAGENT_TOOLS, messages=messages,
                                      output_config={"effort": "low"})
        messages.append({"role": "assistant", "content": resp.content})
        if resp.stop_reason != "tool_use":
            break
        results = []
        for b in resp.content:
            if b.type != "tool_use":
                continue
            if b.name == "report_findings":
                report = dict(b.input)
                break
            out = getattr(box, b.name)(**b.input)
            res.tool_log += box.log
            box.log.clear()
            res.tool_log.append(f"{b.name}({json.dumps(b.input)}) -> "
                                f"{out.get('error') or ('%d results' % len(out['results']) if 'results' in out else 'ok')}")
            results.append({"type": "tool_result", "tool_use_id": b.id, "content": json.dumps(out),
                            "is_error": "error" in out})
        if report is not None:
            break
        messages.append({"role": "user", "content": results})
    res.tool_log += box.log
    if report is None:
        res.status, res.coverage_note = "failed", "Subagent ended without calling report_findings."
        return res
    res.errors, res.coverage_note = report["errors"], report["coverage_note"]
    for c in report["claims"]:                       # provenance checks happen in code, not on trust
        if c["source_id"] not in box.fetched:
            res.rejected.append({**c, "why": "source was not fetched by this subagent"})
            continue
        doc = DOCS[c["source_id"]]
        res.claims.append({**c, "title": doc["title"], "publisher": doc["publisher"], "published": doc["published"],
                           "source_type": doc["type"], "quote_verified": _norm(c["quote"]) in _norm(doc["text"])})
    res.status = "ok" if res.claims and not res.errors else ("partial" if res.claims else "failed")
    return res


# ---------------------------------------------------------------- coordinator
class Coordinator:
    def __init__(self, client):
        self.client = client
        self.events: list[str] = []

    def plan(self, question: str) -> Plan:
        r = self.client.messages.parse(
            model=MODEL, max_tokens=2048, output_format=Plan,
            messages=[{"role": "user", "content": f"Split this research question into 2-4 independent sub-questions "
                       f"that TOGETHER cover every part of it. Give each an id (Q1, Q2, ...) and 2-4 search hints.\n\n"
                       f"QUESTION: {question}"}])
        return r.parsed_output

    def new_hints(self, sq: SubQuestion) -> list[str]:
        r = self.client.messages.parse(
            model=MODEL, max_tokens=1024, output_format=Hints,
            messages=[{"role": "user", "content": f"A search for '{sq.question}' with hints {sq.search_hints} found "
                       "nothing. Suggest different search terms (synonyms, how sources phrase it). REDELEGATE"}])
        return r.parsed_output.search_hints

    def delegate(self, sqs: list[SubQuestion]) -> list[SubResult]:
        with ThreadPoolExecutor(max_workers=len(sqs)) as pool:            # parallel, isolated
            return list(pool.map(lambda sq: run_subagent(self.client, sq), sqs))

    def run(self, question: str) -> dict:
        plan = self.plan(question)
        self.events.append(f"plan: {[s.question for s in plan.subquestions]}")
        results = self.delegate(plan.subquestions)
        # gap check: re-delegate sub-questions with no evidence ONCE, unless the cause was a permission error
        gaps = [r for r in results if not r.claims and not any(e["category"] == "permission" for e in r.errors)]
        for r in gaps:
            hints = self.new_hints(r.sq)
            self.events.append(f"gap: {r.sq.id} had no evidence -> re-delegating with hints {hints}")
            retry = self.delegate([r.sq.model_copy(update={"search_hints": hints})])[0]
            retry.tool_log = r.tool_log + ["--- re-delegated ---"] + retry.tool_log
            results[results.index(r)] = retry
        claims = []
        for r in results:
            for c in r.claims:
                claims.append({"id": f"C{len(claims) + 1}", "subquestion": r.sq.id, **c})
        conflicts = detect_conflicts(claims)
        synthesis = self.synthesise(question, claims, conflicts)
        return {"question": question, "plan": plan, "results": results, "claims": claims,
                "conflicts": conflicts, "synthesis": synthesis, "events": self.events}

    def synthesise(self, question: str, claims: list[dict], conflicts: dict) -> Synthesis:
        slim = [{k: c[k] for k in ("id", "subquestion", "statement", "value", "as_of", "publisher", "source_type",
                                    "published")} for c in claims]
        r = self.client.messages.parse(
            model=MODEL, max_tokens=4096, output_format=Synthesis,
            messages=[{"role": "user", "content":
                       f"Write a short evidence summary for: {question}\nRules: every sentence cites claim IDs; do "
                       "not average conflicting numbers — for each conflict explain why sources differ (dates, "
                       "methods, who published it).\nCONFLICTS_JSON: " + json.dumps(conflicts) +
                       "\nCLAIMS_JSON: " + json.dumps(slim)}])
        syn = r.parsed_output
        known = {c["id"] for c in claims}
        for s in syn.summary:                       # provenance guard: drop citations that do not exist
            bad = [i for i in s.claim_ids if i not in known]
            if bad:
                self.events.append(f"dropped unknown citations {bad} from: {s.text[:60]}")
                s.claim_ids = [i for i in s.claim_ids if i in known]
        syn.summary = [s for s in syn.summary if s.claim_ids]          # uncited sentences don't ship
        return syn


def detect_conflicts(claims: list[dict]) -> dict[str, list[str]]:
    """Same metric, different values => conflict (listed with claim IDs; never silently resolved)."""
    by_metric: dict[str, list[dict]] = {}
    for c in claims:
        by_metric.setdefault(c["metric"], []).append(c)
    return {m: [c["id"] for c in cs] for m, cs in by_metric.items() if len({_norm(c["value"]) for c in cs}) > 1}


# ---------------------------------------------------------------- report
def render_report(out: dict) -> str:
    claims = {c["id"]: c for c in out["claims"]}
    L = [f"# Research report", "", f"**Question:** {out['question']}", "",
         "> Generated from a FICTIONAL training corpus. Every sentence cites claim IDs; every claim links to a source.",
         "", "## Summary", ""]
    for s in out["synthesis"].summary:
        L.append(f"- {s.text} [{', '.join(s.claim_ids)}]")
    L += ["", "## Evidence", "", "| Claim | Sub-question | Statement | Value | As of | Source | Published | Quote verified |",
          "|---|---|---|---|---|---|---|---|"]
    for c in out["claims"]:
        L.append(f"| {c['id']} | {c['subquestion']} | {c['statement']} | {c['value']} | {c['as_of']} | "
                 f"{c['source_id']} | {c['published']} | {'yes' if c['quote_verified'] else 'NO'} |")
    L += ["", "## Conflicts", ""]
    notes = {n.metric: n.explanation for n in out["synthesis"].conflict_notes}
    if not out["conflicts"]:
        L.append("None detected.")
    for metric, ids in out["conflicts"].items():
        L.append(f"### {metric}")
        for i in ids:
            c = claims[i]
            L.append(f"- {i}: **{c['value']}** (as of {c['as_of']}) — {c['publisher']}, {c['source_type']}, "
                     f"published {c['published']}")
        L.append(f"- Assessment: {notes.get(metric, 'No explanation produced — needs human review.')}")
        L.append("")
    L += ["## Coverage and gaps", ""]
    for r in out["results"]:
        errs = "; ".join(f"{e['source_id']}: {e['category']} ({e['message']})" for e in r.errors) or "none"
        L.append(f"- **{r.sq.id}** {r.sq.question} — status **{r.status}**, {len(r.claims)} claims. "
                 f"Access errors: {errs}. {r.coverage_note}")
        for rej in r.rejected:
            L.append(f"  - rejected claim (unverifiable): {rej['statement']} — {rej['why']}")
    L += ["", "## Sources", "", "| ID | Title | Publisher | Type | Published | Used |", "|---|---|---|---|---|---|"]
    used = {c["source_id"] for c in out["claims"]}
    errored = {e["source_id"]: e["category"] for r in out["results"] for e in r.errors}
    for sid in sorted(used | set(errored)):
        d = DOCS[sid]
        L.append(f"| {sid} | {d['title']} | {d['publisher']} | {d['type']} | {d['published']} | "
                 f"{'yes' if sid in used else 'no — ' + errored[sid]} |")
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------- offline scripted models
def _b(b, k):
    return b.get(k) if isinstance(b, dict) else getattr(b, k, None)


def scripted(kw):
    fmt = kw.get("output_format")
    prompt = kw["messages"][0]["content"]
    if fmt is Plan:
        return {"subquestions": [
            {"id": "Q1", "question": "What share of Norland households have a smart meter?",
             "search_hints": ["adoption", "households"]},
            {"id": "Q2", "question": "What stops households adopting smart meters?",
             "search_hints": ["barriers", "privacy", "reasons"]},
            {"id": "Q3", "question": "Do smart meters save households money?",
             "search_hints": ["savings", "money saved"]}]}              # phrasing the library does not use
    if fmt is Hints:
        return {"search_hints": ["bill reduction", "energy cost", "consumption"]}
    if fmt is Synthesis:
        claims = json.loads(prompt.split("CLAIMS_JSON: ")[1])
        conflicts = json.loads(prompt.split("CONFLICTS_JSON: ")[1].split("\nCLAIMS_JSON")[0])
        by_q: dict[str, list[dict]] = {}
        for c in claims:
            by_q.setdefault(c["subquestion"], []).append(c)
        summary = [{"text": f"{qs[0]['statement']}" + (f"; other sources differ (see Conflicts)" if any(
            c["id"] in sum(conflicts.values(), []) for c in qs) else ""), "claim_ids": [c["id"] for c in qs]}
            for qs in by_q.values()]
        summary.append({"text": "Analysts forecast 70% adoption by 2028.", "claim_ids": ["C99"]})  # hallucinated cite
        notes = []
        for metric, ids in conflicts.items():
            cs = [c for c in claims if c["id"] in ids]
            parts = "; ".join(f"{c['id']} {c['value']} ({c['source_type']}, as of {c['as_of']})" for c in cs)
            notes.append({"metric": metric, "explanation":
                          f"{parts}. The sources differ in period and/or method and publisher interest, so both "
                          "figures are reported with their dates instead of being averaged; prefer the independent, "
                          "most recent source for decisions and note the gap."})
        return {"summary": summary, "conflict_notes": notes}
    # --- subagent turns (Messages API with tools) ---
    msgs = kw["messages"]
    hints = re.search(r"SEARCH HINTS: (.*)", prompt).group(1)
    if len(msgs) == 1:
        return [tool_call("search_documents", query=hints.replace(",", ""))]
    last = msgs[-1]["content"]
    outs = [json.loads(_b(b, "content")) for b in last]
    if "results" in outs[0]:
        ids = [r["doc_id"] for r in outs[0]["results"]]
        if not ids:
            return [tool_call("report_findings", claims=[], errors=[],
                              coverage_note=f"No documents matched '{hints}'.")]
        return [text(f"Fetching {len(ids)} documents.")] + [tool_call("fetch_document", doc_id=i) for i in ids]
    claims, errors = [], []
    calls = [b for b in msgs[-2]["content"] if _b(b, "type") == "tool_use"]
    for call, out in zip(calls, outs):
        if "error" in out:
            errors.append({"source_id": _b(call, "input")["doc_id"], "category": out["error"],
                           "message": out["message"]})
            continue
        for line in out["text"].splitlines():
            if line.startswith("FACT:"):
                f = dict(p.strip().split("=", 1) for p in line[5:].split("|"))
                topic = {"adoption": "adoption", "barriers": "barrier", "bill": "bill_reduction"}
                if any(k in hints and v in f["metric"] for k, v in topic.items()):
                    claims.append({"statement": f["statement"], "metric": f["metric"], "value": f["value"],
                                   "as_of": f["as_of"], "source_id": out["doc_id"], "quote": line[5:].strip()})
    return [tool_call("report_findings", claims=claims, errors=errors,
                      coverage_note=f"{len(claims)} claims from {len(outs) - len(errors)} documents.")]


def main(argv: list[str]) -> None:
    args = [a for a in argv[1:] if not a.startswith("--")]
    coord = Coordinator(get_client(scripted, argv))
    out = coord.run(args[0] if args else QUESTION)
    for e in out["events"]:
        print("coordinator:", e)
    for r in out["results"]:
        print(f"\n[{r.sq.id}] {r.status}: {r.sq.question}")
        for t in r.tool_log:
            print("   ", t)
    path = Path(__file__).with_name("report.md")
    path.write_text(render_report(out), encoding="utf-8")
    print(f"\n{len(out['claims'])} claims, {len(out['conflicts'])} conflicts -> {path.name}")


if __name__ == "__main__":
    main(sys.argv)
