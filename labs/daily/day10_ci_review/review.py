"""Day 10 lab — automated PR review with Claude Code in CI.

Online (inside a git repo, Claude Code installed, credentials configured):
    python review.py [prior_findings.json]
Offline (uses a recorded `claude -p --output-format json` envelope):
    python labs/daily/day10_ci_review/review.py --offline

Shows: non-interactive `claude -p`, `--output-format json` + `--json-schema`, least-privilege
`--allowedTools`, a spending cap, defensive envelope parsing, deduplication against findings
already posted, GitHub annotation output and a build decision.
"""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OFFLINE = "--offline" in sys.argv

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["findings"],
          "properties": {"findings": {"type": "array", "items": {
              "type": "object", "additionalProperties": False,
              "required": ["file", "line", "severity", "message", "evidence"],
              "properties": {"file": {"type": "string"}, "line": {"type": "integer"},
                             "severity": {"enum": ["critical", "major", "minor"]},
                             "message": {"type": "string"},
                             "evidence": {"type": "string", "description": "exact code line(s) from the diff"},
                             "fix": {"type": "string"}}}}}}

CRITERIA = ("Report ONLY: bugs, security vulnerabilities, data-loss risks, missing tests for new behaviour. "
            "Do NOT report style (ruff handles it). Every finding needs an exact `evidence` quote from the diff.")


def run_review(prior: list[dict]) -> list[dict]:
    if OFFLINE:
        envelope = json.loads((HERE / "sample_output.json").read_text(encoding="utf-8"))       # recorded real-format envelope
    else:
        prompt = (f"Review `git diff origin/main...HEAD`. {CRITERIA}\n"
                  "Do NOT repeat these already-reported findings unless still unresolved:\n" + json.dumps(prior))
        proc = subprocess.run(
            ["claude", "-p", prompt, "--output-format", "json", "--json-schema", json.dumps(SCHEMA),
             "--allowedTools", "Read,Grep,Glob,Bash(git diff:*)", "--max-budget-usd", "2"],
            capture_output=True, text=True, encoding="utf-8", timeout=900, check=True)
        envelope = json.loads(proc.stdout)
    if envelope.get("is_error"):
        raise RuntimeError(f"Claude Code run failed: {envelope.get('result')}")
    data = envelope.get("structured_output") or json.loads(envelope["result"])   # parse defensively
    return data["findings"]


def dedupe(new: list[dict], prior: list[dict]) -> list[dict]:
    seen = {(f["file"], f["line"], f["message"]) for f in prior}
    out, keys = [], set()
    for f in new:
        k = (f["file"], f["line"], f["message"])
        if k not in seen and k not in keys:
            keys.add(k)
            out.append(f)
    return out


def annotate(findings: list[dict]) -> int:
    for f in findings:
        level = "error" if f["severity"] == "critical" else "warning"
        print(f"::{level} file={f['file']},line={f['line']}::[{f['severity']}] {f['message']}")
    return 1 if any(f["severity"] == "critical" for f in findings) else 0


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    prior_path = Path(args[0]) if args else HERE / "prior_findings.json"
    prior = json.loads(prior_path.read_text(encoding="utf-8")) if prior_path.exists() else []
    raw = run_review(prior)
    findings = dedupe(raw, prior)
    print(f"{len(raw)} findings from Claude, {len(raw) - len(findings)} duplicates removed\n")
    status = annotate(findings)
    print(f"\nbuild decision: {'FAIL (critical finding)' if status else 'pass'}")
    sys.exit(0 if OFFLINE else status)        # offline demo never fails the lab runner
