---
slug: builtin-tools
title: Built-in tools — Read, Write, Edit, Bash, Grep, Glob
day: 7
domain: 2
objectives: ["2.5"]
subtopics: ["Grep vs Glob", "Read, Write and Edit", "Bash", "Incremental codebase exploration", "File systems integration"]
minutes: 30
last_reviewed: 2026-12-12
docs: ["https://code.claude.com/docs/en/settings#tools-available-to-claude", "https://docs.claude.com/en/api/agent-sdk/overview"]
---
## Simple explanation

Imagine you join a company and need to understand its filing room.
- **Glob** is reading the **labels on the folders**: "show me every folder named `*-2025-invoices`". It finds files by **name/path**.
- **Grep** is searching **inside** the papers: "find every page that mentions *refund_policy*". It finds files by **content**.
- **Read** is opening one file and reading it.
- **Edit** is crossing out one exact sentence and writing a new one.
- **Write** is replacing a whole file with a new version.
- **Bash** is using the office machines — running tests, git, scripts.

## Learn

### The built-in tools of Claude Code / Agent SDK

| Tool | Does | Use when |
|---|---|---|
| **Glob** | Match file **paths** by pattern (`**/*.test.tsx`, `src/**/models.py`) | You know the name/extension pattern |
| **Grep** | Search file **contents** by regex (ripgrep-based) | You know a symbol, string or error message |
| **Read** | Read a file (or a range of lines) | You need the actual code |
| **Edit** | Replace an exact, **unique** string in a file | Small targeted change |
| **Write** | Create or fully overwrite a file | New files, or a full rewrite |
| **Bash** | Run shell commands | Tests, builds, git, scripts |

### Edit needs a unique anchor

Edit replaces `old_string` with `new_string`. If `old_string` appears more than once, the edit is ambiguous and fails. Fixes: include more surrounding lines to make it unique; or, when that is impractical, **Read the file and Write the full new content**.

### Incremental exploration beats reading everything

Bad: Read 60 files "to understand the codebase" → context flooded, details lost.
Good:
1. **Grep** for the entry point or symbol (`def process_refund`, `"refund"` route).
2. **Read** that file.
3. Follow imports: Grep for the called function names; Read only those.
4. Trace usage across wrapper modules: Grep for every place the wrapper's exported name is used.

### Bash vs dedicated tools

Dedicated tools (Grep, Glob, Read) are safer, permission-friendly and produce structured output. Use Bash for things only a shell can do (run tests, git, package managers). Permission rules can allow specific commands, e.g. `Bash(pytest:*)`.

## Real-world example

**Software development agent** asked: "Where do we calculate late-payment fees?"
1. `Grep "late_fee|late_payment"` → 3 files.
2. `Read src/billing/fees.py` → `calculate_late_fee()` delegates to `policy.rate_for(tier)`.
3. `Grep "def rate_for"` → `src/billing/policy.py`; Read it.
4. `Grep "calculate_late_fee"` → used by `invoices.py` and a wrapper `billing/api.py`, re-exported as `late_fee`; Grep `late_fee(` to find callers of the wrapper.
Five targeted calls instead of reading the whole `src/` tree.

## Architecture

```
 Question ─▶ Grep (content) ──▶ candidate files ──▶ Read (one) ──▶ follow imports ──▶ Grep callers
              Glob (paths)  ──▶ file list by pattern (e.g. all tests)
 Change   ─▶ Edit (unique anchor)  ──fails (not unique)──▶ Read + Write full file
 Verify   ─▶ Bash (pytest -q)
```

## Python code

Restricting an Agent SDK agent to read-only exploration tools, and letting it run only tests in Bash:

```python
import asyncio
from claude_agent_sdk import ClaudeAgentOptions, query

options = ClaudeAgentOptions(
    model="claude-opus-5-5",
    allowed_tools=["Read", "Grep", "Glob", "Bash(pytest:*)"],   # pre-approved tools
    disallowed_tools=["Write", "Edit"],                          # exploration only
    cwd="./my_repo",
    system_prompt=("Explore incrementally: Grep for symbols first, Read only files you need, "
                   "follow imports. Report file:line evidence for every claim."),
)

async def main():
    async for m in query(prompt="Where are late-payment fees calculated? Cite file:line.", options=options):
        if type(m).__name__ == "ResultMessage":
            print(m.result)

asyncio.run(main())
```

## Hands-on exercise

In the sample repo `labs/projects/claude_code_workflow/sample_app`, answer using only the tool you would choose (write the tool call, e.g. `Grep pattern="..."`):
1. Find all test files. 2. Find where `apply_discount` is defined. 3. Find every caller of the wrapper `pricing.discount`. 4. Change the default currency in one place where the string `"USD"` appears three times.

## Common mistakes

- Using Glob to search for a function name (Glob matches paths, not content).
- Reading entire directories up front.
- Retrying a failing Edit with the same non-unique anchor.
- Using Bash `cat`/`grep` for everything when dedicated tools are available and permission-friendly.

## Exam tips

- "Find files by name/extension pattern" → Glob. "Find usages/definitions/strings" → Grep.
- "Edit fails because the text appears multiple times" → widen the anchor or Read + Write.
- "Understand an unfamiliar codebase" → Grep entry points, Read selectively, follow imports.

## Summary

Glob finds files by path pattern, Grep by content; Read reads; Edit changes a unique snippet; Write replaces whole files; Bash runs commands. Explore incrementally — Grep, Read, follow imports — instead of reading everything, and fall back to Read + Write when an Edit anchor is not unique.

**Knowledge check:** You need every `*.test.tsx` file. Grep or Glob? (Glob.)
