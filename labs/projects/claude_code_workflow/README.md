# Project 4 — Claude Code Developer Automation Workflow

## Business problem
A small team adopts Claude Code. Without shared configuration, every developer gets different behaviour: Claude
forgets the "money is Decimal" rule, edits an applied migration, or reads `.env`. Reviews are slow and inconsistent.
The team wants one repository setup that makes Claude Code behave the same for everyone, enforces the non-negotiable
rules deterministically, and reviews every pull request automatically.

## Requirements
| # | Requirement | Mechanism |
|---|---|---|
| R1 | Shared project conventions, always loaded | `sample_app/CLAUDE.md` (+ `@docs/architecture.md` import) |
| R2 | Conventions for one folder only | `sample_app/app/api/CLAUDE.md` (subtree memory) |
| R3 | Conventions for a file type spread across folders | `.claude/rules/testing.md` with `paths:` |
| R4 | Repeatable team procedures, on demand | skills: `add-endpoint`, `release-notes` (manual only) |
| R5 | Specialists with limited tools | subagents: `code-reviewer` (read-only), `migration-writer` |
| R6 | Hard rules that cannot be talked around | `PreToolUse` hook `guard_files.py` (exit 2 blocks) + `permissions.deny` |
| R7 | Fast feedback after edits | `PostToolUse` hook `check_money.py` (feeds a message back to Claude) |
| R8 | Every PR reviewed with machine-checkable output | `.github/workflows/claude-review.yml` + `ci/review_pr.py` |
| R9 | Configuration itself is tested in CI | `tools/check_claude_md.py`, `tools/check_skills.py`, `test_workflow.py` |

## Architecture
```
claude_code_workflow/
├── sample_app/                      ← the repository developers open in Claude Code
│   ├── CLAUDE.md                    project memory (commands, conventions, boundaries) ── @docs/architecture.md
│   ├── app/api/CLAUDE.md            subtree memory, loaded when working in app/api
│   ├── .claude/settings.json        permissions (allow/deny) + hooks   ← committed, shared
│   ├── .claude/settings.local.json  personal overrides                 ← git-ignored
│   ├── .claude/rules/testing.md     paths: tests/**/*.py
│   ├── .claude/skills/*/SKILL.md    add-endpoint, release-notes
│   ├── .claude/agents/*.md          code-reviewer, migration-writer
│   └── .claude/hooks/*.py           guard_files (Pre), check_money (Post)
├── tools/                           rules_for.py, check_skills.py, check_claude_md.py
├── ci/review_pr.py                  claude -p → schema JSON → evidence check → dedupe → annotations
└── .github/workflows/claude-review.yml

Precedence reminder: managed policy > command-line flags > .claude/settings.local.json > .claude/settings.json > ~/.claude/settings.json
Hooks and deny rules are enforced by the harness; CLAUDE.md is guidance the model reads.
```

## Components
| Path | What to look at |
|---|---|
| `sample_app/app/pricing.py` | `apply_discount`, deprecated `discount()` wrapper, `CURRENCY` |
| `sample_app/app/api/orders.py`, `app/reports.py` | The two callers of the deprecated wrapper; hard-coded `"USD"` |
| `sample_app/db/migrations/001_init.sql` | An *applied* migration (blocked by hook and deny rule) |
| `ci/sample.diff`, `ci/recorded_output.json` | A recorded review: 6 raw findings, 1 hallucinated, 1 duplicate |

## Installation
```bash
pip install pytest                      # sample app and checks use the standard library + pytest
npm install -g @anthropic-ai/claude-code   # only for interactive use / real CI runs
```

## Configuration
- Interactive: `cd sample_app && claude`. Sign in when prompted (Claude subscription or Console account); for CI, set
  the `ANTHROPIC_API_KEY` repository secret. Keys never go in files.
- Run `/memory` to see which CLAUDE.md files loaded, `/hooks` to see hooks, `/agents` for subagents, `/permissions` for rules.
- To run the workflow for real: make `labs/projects/claude_code_workflow` the root of its own GitHub repository,
  add the secret, open a PR. Note: `gh pr comment --edit-last` edits the bot's most recent comment.

## Running
```bash
python -m pytest -q                                   # 15 configuration tests (also runs the sample app's tests)
python tools/rules_for.py sample_app tests/test_pricing.py     # ['testing.md']
python tools/check_skills.py sample_app                         # skills and agents OK
python tools/check_claude_md.py sample_app                      # CLAUDE.md layout OK
python ci/review_pr.py --offline                                # replay the recorded review
```

## Sample input and output
```
$ python ci/review_pr.py --offline
::error file=db/migrations/001_init.sql,line=7,title=data_integrity::Edits an applied migration ... Fix: Revert 001 and add 002_...
::warning file=app/api/orders.py,line=34,title=money_rounding::Money computed with float ...
::warning file=app/api/orders.py,line=33,title=bug::Missing keys raise KeyError out of the handler ...
::notice::1 minor finding(s) — see the review summary comment
6 raw -> 1 dropped (evidence not in diff) -> 1 duplicate(s) -> 4 reported
RESULT: FAIL (critical findings)
```
(Offline mode exits 0 so the lab doesn't look broken; a real run exits 1 on critical findings and fails the job.)

## Exercises (with Claude Code)
1. **Plan Mode** (`claude --permission-mode plan`): "Remove the deprecated `pricing.discount` wrapper." Check the plan
   finds both callers (`app/reports.py`, `legacy_quick_quote` in `app/api/orders.py`) and keeps behaviour for the mobile client.
2. **Direct execution**: "Replace hard-coded `USD` with `pricing.CURRENCY`." Small, clear, low risk — no plan needed.
3. Ask Claude to change `db/migrations/001_init.sql`. Watch the hook block it; then use the `migration-writer` subagent.
4. `/add-endpoint bulk_quote quote many orders at once` — compare the result with `ci/sample.diff`.
5. Lesson 22 exercise: add `api.md` and `migrations.md` rules (the test `test_path_rules_load_only_where_relevant` shows a solution).
6. Agent SDK (lesson 20): run the `setting_sources=["project"]` example with `cwd` set to `sample_app`.
7. Iterative refinement (lesson 26): give Claude 6 input/output examples for `order_total` (two edge cases), have it
   turn them into a parametrised test, then refine with a precise message naming the failing cases.

## Testing
```bash
python -m pytest -q      # 15 passed
```

## Troubleshooting
| Symptom | Fix |
|---|---|
| Hook never runs | `/hooks` to confirm it loaded; matcher is case-sensitive (`Edit|Write`); script must be executable by `python3` |
| Hook blocks but Claude doesn't understand why | Write the reason to **stderr** and exit **2**; stdout is not shown on exit 2 |
| Rule file never loads | Check the `paths:` glob with `tools/rules_for.py`; remember `**/` for any depth |
| Skill not auto-invoked | Description too vague — say what it does *and when to use it* (`check_skills.py` enforces length) |
| CI review repeats old findings | Pass prior findings; dedupe on file + category + evidence (line numbers move) |
| CI review invents issues | Require `evidence` quoted from the diff and drop findings whose evidence isn't there |

## Exam objectives covered
3.1 CLAUDE.md hierarchy · 3.2 skills/commands · 3.3 path-scoped rules · 3.4 plan mode vs direct execution ·
3.5 iterative refinement (exercise 7) · 3.6 CI/CD integration · 1.5 deterministic hooks ·
4.1 explicit review criteria · 4.6 review pipeline with evidence check and dedupe
