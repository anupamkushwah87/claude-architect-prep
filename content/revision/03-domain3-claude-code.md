# Domain 3 summary — Claude Code configuration & workflows (20%)

*Last reviewed 2026-12-12. Instructor summary, not official text.*

## 3.1 CLAUDE.md hierarchy
| Level | Location | Shared? |
|---|---|---|
| Managed/enterprise | deployed by IT | org-wide |
| User | `~/.claude/CLAUDE.md` | no |
| Project | `./CLAUDE.md` or `./.claude/CLAUDE.md` | yes (git) |
| Subdirectory | `pkg/CLAUDE.md` | yes; loaded when working there |
- Keep it concise and current; modularise with `@imports` and `.claude/rules/`. `/memory` edits, `/init` bootstraps.

## 3.2 Skills & commands
- `.claude/skills/<name>/SKILL.md` (frontmatter name + description). Description drives auto-use.
- `disable-model-invocation: true` for side-effecting workflows; `allowed-tools`; `context: fork` for heavy work; `$ARGUMENTS`.
- Facts → CLAUDE.md; procedures → skills; guarantees → hooks/permissions. Share via plugins.

## 3.3 Path-specific rules
- `.claude/rules/*.md` with `paths:` globs (e.g. `**/*.test.ts`). No `paths` = always applies.
- Directory-wide guidance → subdirectory CLAUDE.md; cross-cutting file types → rules. Rules guide; hooks enforce.

## 3.4 Plan mode vs direct execution
- Plan mode for multi-file, architectural or ambiguous work; direct for small clear changes.
- Explore subagent for isolated discovery; persist plans to files; revise when facts change.

## 3.5 Iterative refinement
- Concrete input/output examples, test-driven iteration, specific feedback (case, expected, actual, location), interview pattern.
- Protect tests from being "fixed"; summarise and restart long refinement sessions.

## 3.6 CI/CD
- `claude -p`, `--output-format json` (+ schema), `--allowedTools`, budget/turn limits, secrets in CI store.
- Dedupe against existing comments; explicit review criteria; independent review instance; split passes by concern.
