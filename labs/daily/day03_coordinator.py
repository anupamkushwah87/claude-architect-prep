"""Day 3 lab — hub-and-spoke coordinator with parallel, isolated subagents (Messages API).

Run:  python labs/daily/day03_coordinator.py --offline
      python labs/daily/day03_coordinator.py --offline --no-gap-check   (compare coverage)

Flow: plan (structured output) -> parallel subagents (each its OWN fresh context, explicit brief)
      -> coverage/gap check -> re-delegate missing aspects -> synthesis with citations.
The offline planner deliberately decomposes too narrowly (all three subtopics about radiology).
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.lab import MODEL, banner, final_text, get_client, last_user_text, text  # noqa: E402

QUESTION = "How is AI changing hospital operations? Cover diagnostics, administration and patient flow."
REQUIRED_ASPECTS = ["diagnostics", "administration", "patient flow"]


class Plan(BaseModel):
    subtopics: list[str]


class Finding(BaseModel):
    claim: str
    evidence: str
    source: str
    date: str


class Findings(BaseModel):
    subtopic: str
    findings: list[Finding]


class Coverage(BaseModel):
    missing_aspects: list[str]


# ---------------- offline script (stands in for the model) ----------------
CORPUS = {
    "radiology": Finding(claim="AI triage flags urgent CT scans for earlier reading", evidence="Pilot cut median time-to-read for flagged scans",
                         source="Hospital Imaging Review", date="2025-06-01"),
    "administration": Finding(claim="Ambient documentation reduces after-hours charting", evidence="Survey of 1,200 clinicians",
                              source="Clinical Informatics Journal", date="2025-03-15"),
    "patient flow": Finding(claim="Bed-demand forecasting reduces emergency boarding", evidence="Multi-site deployment report",
                            source="Health Ops Quarterly", date="2024-11-20"),
}


def script(kw):
    fmt = kw.get("output_format")
    if fmt is Plan:                                          # deliberately too narrow
        return {"subtopics": ["radiology triage", "radiology reporting", "radiology workflow"]}
    if fmt is Findings:
        sub = last_user_text(kw).lower().split("subtopic:")[1].split("\n")[0].strip()
        topic = next((k for k in CORPUS if k in sub), "radiology")
        return {"subtopic": sub, "findings": [CORPUS[topic].model_dump()]}
    if fmt is Coverage:
        covered = last_user_text(kw).lower().split("covered:", 1)[1]
        return {"missing_aspects": [a for a in REQUIRED_ASPECTS
                                    if a not in covered and not (a == "diagnostics" and "radiology" in covered)]}
    rows = last_user_text(kw).split("(claim | source | date):", 1)[1].strip().splitlines()
    cited = sorted({f"{c.strip()} [{s.strip()}, {d.strip()}]" for c, s, d in (r.split("|") for r in rows)})
    return [text("Synthesis (offline): " + "; ".join(cited))]


client = get_client(script)


# ---------------- the coordinator ----------------
def plan(question: str) -> list[str]:
    r = client.messages.parse(model=MODEL, max_tokens=1000, output_format=Plan,
                              system="You are a research coordinator. Decompose questions into 3-5 NON-overlapping subtopics that together cover every aspect the user asked for.",
                              messages=[{"role": "user", "content": question}])
    return r.parsed_output.subtopics


def run_subagent(subtopic: str, constraints: str) -> Findings:
    brief = (f"Subtopic: {subtopic}\nOverall question: {QUESTION}\nConstraints: {constraints}\n"
             "Return 1-3 findings. Each must have a claim, the evidence, a named source and its date. "
             "If you cannot find evidence, return an empty list — do not invent sources.")
    r = client.messages.parse(model=MODEL, max_tokens=1500, output_format=Findings,     # fresh context
                              system="You are a research subagent. You only know what is in this brief.",
                              messages=[{"role": "user", "content": brief}])
    return r.parsed_output


def delegate(subtopics: list[str]) -> list[Findings]:
    with ThreadPoolExecutor(max_workers=5) as pool:                                     # parallel
        return list(pool.map(lambda s: run_subagent(s, "hospital settings; 2023 or later"), subtopics))


def coverage_gaps(results: list[Findings]) -> list[str]:
    summary = "\n".join(f"{r.subtopic}: {f.claim}" for r in results for f in r.findings)
    r = client.messages.parse(model=MODEL, max_tokens=500, output_format=Coverage,
                              system="Compare research coverage with the required aspects. List aspects with no supporting finding.",
                              messages=[{"role": "user", "content": f"Required: {REQUIRED_ASPECTS}\nCovered:\n{summary}"}])
    return r.parsed_output.missing_aspects


def synthesise(results: list[Findings]) -> str:
    rows = [f"{f.claim} | {f.source} | {f.date}" for r in results for f in r.findings]
    r = client.messages.create(model=MODEL, max_tokens=1500,
                               system="Write a short answer citing [source, date] for every claim. Mention gaps.",
                               messages=[{"role": "user", "content": QUESTION + "\nFindings (claim | source | date):\n" + "\n".join(rows)}])
    return final_text(r)


if __name__ == "__main__":
    banner("1. Plan")
    subtopics = plan(QUESTION)
    print(subtopics)
    banner("2. Parallel subagents (isolated contexts)")
    results = delegate(subtopics)
    for r in results:
        print(f"- {r.subtopic}: {[f.claim for f in r.findings]}")
    if "--no-gap-check" not in sys.argv:
        banner("3. Gap check")
        missing = coverage_gaps(results)
        print("missing:", missing)
        if missing:
            results += delegate(missing)                          # re-delegate only what is missing
            print("after re-delegation missing:", coverage_gaps(results))
    banner("4. Synthesis")
    print(synthesise(results))
    covered = {a for a in REQUIRED_ASPECTS for r in results if a in r.subtopic.lower()} | (
        {"diagnostics"} if any("radiology" in r.subtopic.lower() for r in results) else set())
    print(f"\nCoverage: {len(covered)}/{len(REQUIRED_ASPECTS)} required aspects -> {sorted(covered)}")
