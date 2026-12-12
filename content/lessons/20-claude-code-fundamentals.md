---
slug: claude-code-fundamentals
title: What Claude Code is — architecture, installation and settings
day: 8
domain: 3
objectives: ["3.1", "3.2"]
subtopics: ["What is Claude Code?", "Claude Code architecture", "Installation and configuration", "Settings hierarchy", "Permissions and security basics", "Context management commands"]
minutes: 35
last_reviewed: 2026-12-12
docs: ["https://code.claude.com/docs/en/overview", "https://code.claude.com/docs/en/settings", "https://code.claude.com/docs/en/iam"]
---
## Simple explanation

**Claude Code** is Claude working as a **pair-programmer inside your project**. Instead of copying code into a chat window, you start Claude Code in your repository and it can read files, search, edit, run tests and use git — asking your permission for risky actions.

Under the hood it is exactly what you learned on Days 1–7: an **agentic loop** with **built-in tools** (Read, Edit, Bash, Grep…), **MCP** connections, **subagents**, **hooks** and **memory files** (CLAUDE.md) that tell it how your team works.

## Learn

### Where it runs

Terminal CLI (`claude`), IDE extensions (VS Code, JetBrains), desktop app, web, and non-interactively in CI (`claude -p`). The same configuration files apply everywhere.

### Installation (summary)

```bash
# Native installer (see docs for Windows/Homebrew options)
curl -fsSL https://claude.ai/install.sh | bash
cd my-project && claude          # first run: log in, then start working
```

### The configuration layers

| What | File(s) | Shared with team? |
|---|---|---|
| **Memory / instructions** | `~/.claude/CLAUDE.md` (user), `./CLAUDE.md` or `./.claude/CLAUDE.md` (project), subdirectory `CLAUDE.md`, `.claude/rules/*.md` | Project files: yes; user: no |
| **Settings** (permissions, hooks, env, model) | `~/.claude/settings.json` (user), `.claude/settings.json` (project, shared), `.claude/settings.local.json` (project, personal, git-ignored), managed/enterprise policy settings | Project `settings.json`: yes |
| **MCP servers** | `.mcp.json` (project), user/local config | `.mcp.json`: yes |
| **Commands / skills / agents** | `.claude/commands/`, `.claude/skills/`, `.claude/agents/` (project) and `~/.claude/...` (user) | Project: yes |

Precedence for settings, highest first: **managed (enterprise) policy → command-line arguments → local project → shared project → user**. Managed policies cannot be overridden.

### Permissions

Permission rules in settings decide which tool uses run without asking:

```json
{
  "permissions": {
    "allow": ["Bash(npm run test:*)", "Read", "Grep", "Glob"],
    "ask":   ["Bash(git push:*)"],
    "deny":  ["Read(./.env)", "Read(./secrets/**)", "Bash(curl:*)"]
  }
}
```

Permission **modes** (cycle with Shift+Tab in the CLI): default (ask), accept-edits, **plan** (read-only planning), and others such as bypass for sandboxed automation.

### Context management commands

| Command | Purpose |
|---|---|
| `/init` | Generate a starter CLAUDE.md from the repo |
| `/memory` | See/edit loaded memory files |
| `/context` | See what is filling the context window |
| `/compact [focus]` | Summarise the conversation to free context |
| `/clear` | Start fresh in the same session window |
| `/agents`, `/hooks`, `/mcp`, `/permissions` | Manage subagents, hooks, MCP servers, permissions |

> **Version note:** Claude Code evolves quickly (e.g. custom commands have been merged into skills, the subagent tool once called *Task* is now shown as *Agent*). The exam targets durable concepts: hierarchy, scoping, sharing, plan vs direct execution, CI usage. Always check `code.claude.com/docs` for exact current syntax.

## Real-world example

**Team-wide configuration.** A 12-person team standardises Claude Code: `CLAUDE.md` with build/test commands and architecture notes; `.claude/settings.json` allowing `pytest` and `ruff`, denying reads of `.env`; `.mcp.json` with the issue tracker; a `/review` skill. New hires clone the repo and get identical behaviour on day one. Personal preferences (e.g. "explain in Portuguese") go into each person's `~/.claude/CLAUDE.md`.

## Architecture

```
            ┌──────────────── Claude Code (host) ────────────────┐
 you ──────▶│ agentic loop  ── built-in tools (Read/Edit/Bash/…) │──▶ your repo, shell, git
            │   ▲ memory: CLAUDE.md hierarchy + rules            │
            │   ▲ settings: permissions · hooks · env · model    │
            │   ▲ skills/commands · subagents · MCP clients ─────┼──▶ MCP servers
            └────────────────────────────────────────────────────┘
 precedence: managed policy > CLI args > .claude/settings.local.json > .claude/settings.json > ~/.claude/settings.json
```

## Python code

Claude Code's engine is available to Python as the Agent SDK. This script mirrors a project's Claude Code setup by loading the same settings sources:

```python
import asyncio
from claude_agent_sdk import ClaudeAgentOptions, query

options = ClaudeAgentOptions(
    model="claude-opus-5-5",
    cwd="labs/projects/claude_code_workflow/sample_app",
    setting_sources=["project"],          # load CLAUDE.md, .claude/settings.json, skills from the repo
    permission_mode="plan",              # read-only: explore and propose, no edits
)

async def main():
    async for m in query(prompt="Summarise this project's conventions from its CLAUDE.md files.", options=options):
        if type(m).__name__ == "ResultMessage":
            print(m.result)

asyncio.run(main())
```

`setting_sources` controls which configuration layers the SDK loads (user, project, local) — useful to make CI runs reproducible by loading only project settings.

## Hands-on exercise

Day 8 lab: in `labs/daily/day08_claude_code_setup/`, create `CLAUDE.md`, `.claude/settings.json` with the permission rules above, and a `.gitignore` entry for `.claude/settings.local.json`. Run `python check_config.py <folder>` to verify the layout.

## Common mistakes

- Putting team rules in `~/.claude/CLAUDE.md` (only you get them).
- Committing `settings.local.json` with personal or secret values.
- Allowing broad Bash patterns (`Bash(*)`) in shared settings.
- Assuming settings in `settings.json` override enterprise policy.

## Exam tips

- Shared vs personal: project files in `.claude/` and `CLAUDE.md` are shared via git; `~/.claude/*` and `*.local.*` are personal.
- Policy/managed settings win over everything.
- `/memory` verifies which instruction files are loaded; `/compact` and `/context` manage context.

## Summary

Claude Code is Claude's agent loop with built-in tools running in your project. Behaviour comes from layered memory files, settings (permissions, hooks), MCP configuration and reusable skills/agents — project layers are shared through git, user and local layers are personal, and managed policy overrides all.

**Knowledge check:** Which file should hold a permission rule the whole team must share? (`.claude/settings.json` in the repo.)
