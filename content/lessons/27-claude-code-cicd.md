---
slug: claude-code-cicd
title: Claude Code in CI/CD pipelines and Git workflows
day: 10
domain: 3
objectives: ["3.6", "4.6"]
subtopics: ["Claude Code in CI/CD pipelines", "Non-interactive mode (-p)", "Structured JSON output", "Git and repository workflows", "Permissions in automation", "Avoiding duplicate review comments"]
minutes: 40
last_reviewed: 2026-12-12
docs: ["https://code.claude.com/docs/en/headless", "https://code.claude.com/docs/en/github-actions", "https://code.claude.com/docs/en/cli-reference"]
---
## Simple explanation

In a CI pipeline there is **no human at the keyboard**. If Claude Code stops to ask "may I run this command?", the job hangs until it times out. So in CI you run Claude Code in **print mode** (`-p`): give it the task, pre-approve exactly the tools it needs, and ask for **machine-readable JSON** so your pipeline can post comments or fail the build.

## Learn

### Non-interactive essentials

| Flag | Purpose |
|---|---|
| `-p` / `--print "<prompt>"` | Run once, print the result, exit — no interactive prompts |
| `--output-format json` | Wrap the result in JSON (result text, cost, session id…) |
| `--output-format stream-json` | Stream events as JSON lines |
| `--json-schema '<schema>'` | Ask for output that validates against your JSON Schema (structured result) |
| `--allowedTools "Read,Grep,Bash(pytest:*)"` | Pre-approve tools so nothing blocks on a prompt |
| `--permission-mode` | e.g. `plan` for read-only review jobs |
| `--max-budget-usd N` | Spending cap for automation (verified in Claude Code 2.1 `--help`) |

```bash
claude -p "Review this PR's diff (git diff origin/main...HEAD). Report only bugs and security issues." \
  --output-format json \
  --json-schema "$(cat .github/review-schema.json)" \
  --allowedTools "Read,Grep,Glob,Bash(git diff:*)" \
  --max-budget-usd 2 > review.json
```

> **Official (concept):** print mode is the documented way to run Claude Code in scripts and CI; the official GitHub Action (`anthropics/claude-code-action`) wraps it for PR and issue workflows. Exact JSON field names can change between versions — parse defensively.

### Project context in CI

CI runs read the repo's **project** CLAUDE.md, rules and `.claude/settings.json` — another reason team conventions must not live in user scope.

### Review quality patterns

- **Independent reviewer:** a fresh Claude Code instance reviewing a diff catches more than asking the session that wrote the code to review itself (it retains its own reasoning and assumptions).
- **Avoid duplicate comments on re-runs:** pass the **previous review findings** (or existing PR comments) and ask for only new or still-unresolved issues.
- **Avoid duplicate test suggestions:** give the reviewer the **existing test files** so it doesn't propose tests that already exist.
- **Explicit criteria** keep false positives down (Day 11).

### Secrets and permissions

- `ANTHROPIC_API_KEY` from the CI secret store — never in the repo.
- Least-privilege tools: review jobs need read tools and `git diff`, not `Bash(*)` or Write.
- Run on trusted events; be careful with PRs from forks (untrusted content → prompt injection risk).

## Real-world example

**Claude Code for continuous integration.** A payments team adds a PR review job. Version 1 posted 30 comments per run, many repeated after each push, and some suggested tests that already existed. Version 2: (1) `--json-schema` returns `findings[{file, line, severity, category, message, fix}]`; (2) the previous run's findings are passed in and the prompt says "report only new or unresolved issues"; (3) existing tests for touched modules are included; (4) only `critical` and `major` are posted inline, the rest summarised. Comment volume fell 70% and developers stopped ignoring the bot.

## Architecture

```
 PR opened/updated ─▶ CI job
   ├─ checkout + git diff origin/main...HEAD
   ├─ prior_findings.json (from last run / PR comments)
   ├─ claude -p "<review prompt + criteria>" --output-format json --json-schema schema.json
   │          --allowedTools "Read,Grep,Glob,Bash(git diff:*)"  (non-interactive, read-only)
   ├─ parse JSON ─▶ dedupe vs prior ─▶ post inline comments (critical/major)
   └─ fail build if any critical
```

## Python code

`labs/daily/day10_ci_review/review.py` (excerpt) — runs Claude Code, parses the structured result, removes duplicates and decides the build status:

```python
import json, subprocess, sys

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["findings"],
          "properties": {"findings": {"type": "array", "items": {
              "type": "object", "additionalProperties": False,
              "required": ["file", "line", "severity", "message"],
              "properties": {"file": {"type": "string"}, "line": {"type": "integer"},
                             "severity": {"enum": ["critical", "major", "minor"]},
                             "message": {"type": "string"}, "fix": {"type": "string"}}}}}}

def run_review(prior: list[dict]) -> list[dict]:
    prompt = ("Review `git diff origin/main...HEAD` for bugs and security issues only. "
              "Do NOT repeat these already-reported findings unless still unresolved:\n"
              + json.dumps(prior))
    proc = subprocess.run(
        ["claude", "-p", prompt, "--output-format", "json", "--json-schema", json.dumps(SCHEMA),
         "--allowedTools", "Read,Grep,Glob,Bash(git diff:*)", "--max-budget-usd", "2"],
        capture_output=True, text=True, timeout=900, check=True)
    envelope = json.loads(proc.stdout)
    data = envelope.get("structured_output") or json.loads(envelope["result"])   # parse defensively
    return data["findings"]

def dedupe(new: list[dict], prior: list[dict]) -> list[dict]:
    seen = {(f["file"], f["line"], f["message"]) for f in prior}
    return [f for f in new if (f["file"], f["line"], f["message"]) not in seen]

if __name__ == "__main__":
    prior = json.load(open("prior_findings.json")) if len(sys.argv) > 1 else []
    findings = dedupe(run_review(prior), prior)
    for f in findings:
        print(f"::{'error' if f['severity'] == 'critical' else 'warning'} file={f['file']},line={f['line']}::{f['message']}")
    sys.exit(1 if any(f["severity"] == "critical" for f in findings) else 0)
```

(The lab runs offline with a recorded `claude` output so you can test the parsing and dedupe logic without an API key.)

## Hands-on exercise

1. `python labs/daily/day10_ci_review/review.py --offline` and inspect the annotations.
2. Add a rule that posts `minor` findings only as a summary count.
3. Open `labs/projects/claude_code_workflow/.github/workflows/claude-review.yml` and identify: the secret, the allowed tools, the schema, and where prior findings come from.

## Common mistakes

- Running interactive `claude` in CI → job hangs waiting for input/permission.
- Parsing free-text output with regexes instead of using JSON/schema output.
- Self-review by the generating session as the only quality gate.
- Re-posting the same findings on every push.
- Giving CI broad write/shell permissions.

## Exam tips

- "CI job hangs" → use `-p` (print/non-interactive) and pre-approved tools.
- "Need machine-parsable findings" → `--output-format json` (+ `--json-schema`).
- "Duplicate comments after new commits" → pass prior findings and request only new/unresolved issues.
- "Reviewer suggests tests that exist" → provide existing test files.
- Independent review instance > self-review.

## Summary

Run Claude Code in CI with `-p`, pre-approved least-privilege tools, `--output-format json` and `--json-schema` for structured results; rely on project CLAUDE.md for context; use an independent reviewer instance; feed prior findings and existing tests to avoid duplicates; keep secrets in the CI secret store.

**Knowledge check:** Why does a CI run need `--allowedTools` (or equivalent settings)? (So it never stops to ask permission with no human present.)
