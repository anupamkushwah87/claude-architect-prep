"""Automated PR review with Claude Code in CI (objectives 3.6, 4.6 multi-pass ideas, 1.5 deterministic gates).

  python ci/review_pr.py --offline                       # replay ci/recorded_output.json against ci/sample.diff
  python ci/review_pr.py --base origin/main              # real run inside a git checkout (needs `claude` + credentials)

Pipeline:
  1. claude -p (non-interactive) with explicit review criteria, read-only tools and a JSON schema
  2. evidence check   - drop findings whose evidence is not in the diff (likely hallucinated)
  3. dedupe           - drop findings already reported on this PR (prior_findings.json)
  4. annotations      - GitHub ::error / ::warning lines; minor findings only counted
  5. exit code        - 1 if any critical finding remains (fails the job)
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCHEMA = json.loads((HERE / "review_schema.json").read_text(encoding="utf-8"))

CRITERIA = """Review ONLY the changes in the diff below for this repository.
Report:
- critical: data loss or corruption, security vulnerabilities, edits to applied migrations
- major: incorrect results (money maths not using Decimal, unhandled exceptions escaping handlers)
- minor: missing tests for new behaviour, project-convention violations listed in CLAUDE.md
Do NOT report: style or formatting, naming preferences, anything outside the diff.
For every finding, `evidence` must be copied exactly from the diff. If unsure, leave the finding out.
Already reported on this PR (do not repeat unless the code changed):
{prior}

DIFF:
{diff}"""


def run_claude(diff: str, prior: list[dict], cwd: Path) -> dict:
    cmd = ["claude", "-p", CRITERIA.format(prior=json.dumps(prior), diff=diff),
           "--output-format", "json", "--json-schema", json.dumps(SCHEMA),
           "--allowedTools", "Read,Grep,Glob", "--permission-mode", "dontAsk", "--max-budget-usd", "2"]
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", timeout=900)
    if proc.returncode != 0:
        raise SystemExit(f"claude failed ({proc.returncode}): {proc.stderr[-500:]}")
    return json.loads(proc.stdout)


def findings_from(envelope: dict) -> list[dict]:
    if envelope.get("is_error"):
        raise SystemExit(f"review run reported an error: {envelope.get('result')}")
    data = envelope.get("structured_output") or json.loads(envelope["result"])
    return data["findings"]


def _clean(s: str) -> str:
    return " ".join(s.lstrip("+- ").split())


def evidence_in_diff(findings: list[dict], diff: str) -> tuple[list[dict], list[dict]]:
    diff_lines = {_clean(l) for l in diff.splitlines()}
    flat = " ".join(diff_lines)
    kept, dropped = [], []
    for f in findings:
        (kept if _clean(f["evidence"]) in diff_lines or _clean(f["evidence"]) in flat else dropped).append(f)
    return kept, dropped


def dedupe(findings: list[dict], prior: list[dict]) -> tuple[list[dict], list[dict]]:
    """Line numbers move between pushes, so identity = file + category + evidence."""
    seen = {(p["file"], p["category"], _clean(p["evidence"])) for p in prior}
    new, dup = [], []
    for f in findings:
        (dup if (f["file"], f["category"], _clean(f["evidence"])) in seen else new).append(f)
    return new, dup


def annotate(findings: list[dict]) -> list[str]:
    out = []
    for f in findings:
        if f["severity"] == "minor":
            continue
        level = "error" if f["severity"] == "critical" else "warning"
        out.append(f"::{level} file={f['file']},line={f['line']},title={f['category']}::{f['message']} Fix: {f['fix']}")
    minor = sum(f["severity"] == "minor" for f in findings)
    if minor:
        out.append(f"::notice::{minor} minor finding(s) — see the review summary comment")
    return out


def summary_markdown(findings: list[dict]) -> str:
    rows = "\n".join(f"| {f['severity']} | `{f['file']}:{f['line']}` | {f['category']} | {f['message']} |" for f in findings)
    return ("<!-- claude-review -->\n## Claude review\n\n| Severity | Location | Category | Finding |\n|---|---|---|---|\n"
            f"{rows or '| - | - | - | No findings |'}\n\n<details><summary>machine-readable</summary>\n\n```json\n"
            f"{json.dumps(findings)}\n```\n</details>\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--base", default="origin/main")
    ap.add_argument("--prior", default=str(HERE / "prior_findings.json"))
    ap.add_argument("--summary-out")
    a = ap.parse_args(argv)
    prior = json.loads(Path(a.prior).read_text(encoding="utf-8")) if Path(a.prior).exists() else []
    if a.offline:
        diff = (HERE / "sample.diff").read_text(encoding="utf-8")
        envelope = json.loads((HERE / "recorded_output.json").read_text(encoding="utf-8"))
    else:
        diff = subprocess.run(["git", "diff", f"{a.base}...HEAD"], capture_output=True, text=True, encoding="utf-8", check=True).stdout
        if not diff.strip():
            print("No changes to review.")
            return 0
        envelope = run_claude(diff, prior, Path.cwd())
    raw = findings_from(envelope)
    kept, unsupported = evidence_in_diff(raw, diff)
    new, duplicates = dedupe(kept, prior)
    for line in annotate(new):
        print(line)
    print(f"{len(raw)} raw -> {len(unsupported)} dropped (evidence not in diff) -> {len(duplicates)} duplicate(s) "
          f"-> {len(new)} reported", file=sys.stderr)
    if a.summary_out:
        Path(a.summary_out).write_text(summary_markdown(new + duplicates), encoding="utf-8")
    critical = any(f["severity"] == "critical" for f in new)
    print("RESULT:", "FAIL (critical findings)" if critical else "PASS", file=sys.stderr)
    return 1 if critical and not a.offline else 0


if __name__ == "__main__":
    sys.exit(main())
