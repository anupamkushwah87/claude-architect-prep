---
slug: claude-code-subagents-hooks
title: Subagents and hooks in Claude Code
day: 9
domain: 3
objectives: ["3.2", "1.5", "1.3"]
subtopics: ["Subagents in Claude Code", "Hooks", "Hook events and matchers", "Exit codes and JSON decisions", "Team-wide reusable workflows"]
minutes: 35
last_reviewed: 2026-12-12
docs: ["https://code.claude.com/docs/en/sub-agents", "https://code.claude.com/docs/en/hooks", "https://code.claude.com/docs/en/hooks-guide"]
---
## Simple explanation

**Subagents** in Claude Code are **specialist colleagues** you can define once and reuse: a "code reviewer" who only reads, a "test writer" who may edit only test files. Claude hands them a job; they work in their **own context** and report back a summary.

**Hooks** are **automatic reflexes** you configure: "every time a file is edited, run the formatter", "before any Bash command, block `rm -rf`". They run as ordinary programs, so they happen **every time**, not only when Claude remembers.

## Learn

### Defining a subagent

`.claude/agents/code-reviewer.md` (project) or `~/.claude/agents/` (personal):

```markdown
---
name: code-reviewer
description: Reviews diffs for bugs, security and missing tests. Use proactively after code changes.
tools: Read, Grep, Glob, Bash
model: inherit
---
You are a senior reviewer. Review only the files you are given. For each finding give
file:line, the problem, severity and a concrete fix. Do not modify files.
```

- `description` tells the main agent **when** to delegate.
- `tools` limits what the subagent can do (least privilege).
- The subagent has its **own context window** — great for verbose exploration; only its final report returns.
- Subagents cannot spawn further subagents.

Built-in examples include an **Explore** subagent used to search a codebase without filling the main context.

### Hooks configuration

Hooks live in settings files (`.claude/settings.json` for the team):

```json
{
  "hooks": {
    "PreToolUse": [
      {"matcher": "Edit|Write",
       "hooks": [{"type": "command", "command": "python .claude/hooks/protect_secrets.py"}]}
    ],
    "PostToolUse": [
      {"matcher": "Edit|Write",
       "hooks": [{"type": "command", "command": "ruff format --quiet \"$CLAUDE_PROJECT_DIR\""}]}
    ]
  }
}
```

The hook program receives the event as **JSON on stdin** (tool name, tool input, session info). It answers with:
- **exit code 0** → proceed (stdout may add context in some events);
- **exit code 2** → **block** the action; stderr is fed back to Claude as the reason;
- or structured **JSON output** (e.g. `permissionDecision: "deny"` with a reason) for finer control.

### Hook events (common)

`PreToolUse`, `PostToolUse`, `UserPromptSubmit`, `Stop`, `SubagentStop`, `SessionStart`, `PreCompact`, `Notification`.

> **Instructor note:** Same principle as Agent SDK hooks (Day 4): prompts are guidance; hooks are guarantees.

## Real-world example

**Claude Code in software development.** A fintech team requires: never edit `.env*` or `infra/prod/**`; always format Python after edits; always run unit tests before Claude says it is done.
- PreToolUse hook on `Edit|Write` blocks protected paths (exit 2 with a reason).
- PostToolUse hook formats edited files.
- Stop hook runs `pytest -q`; if tests fail it blocks stopping and returns the failure so Claude keeps working.
- A `test-writer` subagent with `tools: Read, Grep, Glob, Edit` and instructions to touch only `tests/**`.

## Architecture

```
 Claude ─▶ Edit(file=".env") ─▶ PreToolUse hook (matcher Edit|Write) ─▶ exit 2 + "protected file"
                                                                          │
                                       Claude sees reason, chooses another approach ◀──┘
 Claude ─▶ Edit(app/x.py) ─▶ allowed ─▶ PostToolUse hook ─▶ ruff format
 Claude: "done" ─▶ Stop hook ─▶ pytest fails? ─▶ block stop, return failures ─▶ Claude continues
 Main agent ─▶ delegates "review diff" ─▶ code-reviewer subagent (own context, read-only) ─▶ summary
```

## Python code

`.claude/hooks/protect_secrets.py` — a PreToolUse hook (tested offline in the Day 9 lab):

```python
#!/usr/bin/env python3
"""Block edits to secret or production files. Reads the hook event JSON from stdin."""
import json
import sys
from fnmatch import fnmatch

PROTECTED = [".env", ".env.*", "*/.env", "*/.env.*", "infra/prod/*", "*.pem"]

def main() -> int:
    event = json.load(sys.stdin)                         # {"tool_name": "...", "tool_input": {...}, ...}
    path = event.get("tool_input", {}).get("file_path", "")
    rel = path.split(event.get("cwd", "") + "/", 1)[-1]  # make relative to the project
    if any(fnmatch(rel, pat) for pat in PROTECTED):
        print(f"Blocked: {rel} is protected. Ask a human to change secrets or production config.",
              file=sys.stderr)                            # stderr is shown to Claude
        return 2                                          # exit code 2 = block this tool call
    return 0                                              # allow

if __name__ == "__main__":
    sys.exit(main())
```

Line notes: hooks get JSON on stdin; `tool_input.file_path` is where Edit/Write put the target path; exit code 2 blocks and the stderr message becomes Claude's feedback; exit 0 lets the call proceed.

## Hands-on exercise

`python labs/daily/day09_skills_hooks/test_hook.py` feeds sample events to the hook and checks the exit codes. Extend `PROTECTED` with `migrations/applied/*` and add a test. Then write `.claude/agents/test-writer.md` restricted to reading and editing.

## Common mistakes

- Expecting a CLAUDE.md sentence to block dangerous actions reliably.
- Hooks with exit code 1 when you meant to block (only exit 2 blocks in the documented convention; other non-zero codes are reported as hook errors).
- Subagents given all tools, defeating their purpose.
- Putting personal hooks in shared settings (they then run for everyone).

## Exam tips

- Deterministic enforcement in Claude Code → hooks (PreToolUse to block, PostToolUse to post-process).
- Verbose investigation polluting the main context → delegate to a subagent (or Explore).
- Team-shared agents/hooks go in project `.claude/`.

## Summary

Claude Code subagents are Markdown-defined specialists with their own context, tools and model; hooks are commands triggered on lifecycle events that can block (exit code 2 / deny decision) or post-process actions. Together they turn team conventions into reliable, reusable workflows.

**Knowledge check:** Which exit code from a PreToolUse command hook blocks the tool call? (2.)
