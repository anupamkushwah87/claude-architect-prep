---
slug: mcp-configuration
title: Configuring MCP servers — scopes, secrets and permissions
day: 6
domain: 2
objectives: ["2.4"]
subtopics: ["MCP configuration", "Connecting Claude to MCP servers", "Project vs user scope (.mcp.json)", "Environment variable expansion", "Tool permissions and security", "Community vs custom servers"]
minutes: 35
last_reviewed: 2026-12-12
docs: ["https://code.claude.com/docs/en/mcp", "https://code.claude.com/docs/en/settings", "https://docs.claude.com/en/docs/agents-and-tools/mcp-connector"]
---
## Simple explanation

Think of MCP servers as **apps on a shared office tablet**. Some apps should be installed for **the whole team** (everyone working on this project needs the ticket system) — those go in a list kept **with the project**. Some apps are **personal** (your own notes tool) — those go in **your own** settings. And you never write passwords on the tablet's sticky notes; the app reads them from a locked drawer (**environment variables**).

## Learn

### Where Claude Code reads MCP configuration

| Scope | Stored in | Shared via git? | Use for |
|---|---|---|---|
| **Project** | `.mcp.json` at the repository root | ✅ Yes | Servers the whole team needs for this repo |
| **User** | Your user config (`~/.claude.json`) | ❌ No | Personal servers you want in every project |
| **Local** (default for `claude mcp add`) | Your user config, tied to this project path | ❌ No | Personal servers for one project / experiments |

Adding servers from the command line:

```bash
claude mcp add --transport http jira https://mcp.example.com/jira --scope project
claude mcp add deploy-db --scope project -- python tools/deploy_db_server.py
claude mcp list          # see configured servers;  /mcp inside a session shows status/auth
```

> **Official (Claude Code docs, summarised):** project-scoped servers live in `.mcp.json` and are meant to be checked in; Claude Code asks for approval before using project servers from a checked-out repo. `.mcp.json` supports `${VAR}` and `${VAR:-default}` expansion.

### `.mcp.json` example with secrets kept out of git

```json
{
  "mcpServers": {
    "github": {
      "type": "http",
      "url": "https://api.githubcopilot.com/mcp/",
      "headers": {"Authorization": "Bearer ${GITHUB_TOKEN}"}
    },
    "deploy-db": {
      "command": "python",
      "args": ["tools/deploy_db_server.py"],
      "env": {"DEPLOY_DB_URL": "${DEPLOY_DB_URL}"}
    }
  }
}
```

Every developer exports `GITHUB_TOKEN` in their own shell or secret manager; the file in git contains no secrets.

### Permissions and security

- Claude Code asks before running tools unless permission rules allow them. MCP tools are named `mcp__<server>__<tool>`, so rules can target them, e.g. allow `mcp__deploy-db__list_deployments` but not `mcp__deploy-db__rollback`.
- Least privilege on the server side: read-only database user, scoped API tokens.
- Only connect servers you trust: a server's tool descriptions and outputs enter the model's context and could carry **prompt injection**.
- Remote servers should use proper auth (OAuth/bearer tokens), not shared passwords.

### Community vs custom servers

| Situation | Choose |
|---|---|
| Standard SaaS (GitHub, Jira, Slack, databases) | Existing maintained/vendor server |
| Team-specific workflow or internal system | Custom server |
| Existing server lacks one capability | Wrap or extend rather than rebuild everything |

### All tools available together

Tools from all configured servers are discovered at connection and offered together. That is convenient — and another reason to keep each server's tool list focused (Lesson: tool distribution).

## Real-world example

A new developer joins and complains that Claude Code "can't see Jira" while teammates' sessions can. Investigation: the Jira server had been added by the team lead with the default **local** scope, which lives only in the lead's user config. Fix: re-add with `--scope project`, commit `.mcp.json` with `${JIRA_TOKEN}`, and document the variable in the README. Every clone now gets the server (after approving it).

## Architecture

```
 repo/.mcp.json  (git, shared, no secrets) ─┐
 ~/.claude.json  (user + local scopes)      ├─▶ Claude Code merges ─▶ connects one client per server
 env: GITHUB_TOKEN, DEPLOY_DB_URL           ─┘        │
                                                      ▼
                            permission rules: allow mcp__deploy-db__list_* ; ask/deny for writes
```

## Python code

Using an MCP server from **your own** Python agent (outside Claude Code) with the MCP client and the Anthropic SDK: list the server's tools, convert them to Claude tool definitions, and forward calls.

```python
import asyncio, json
import anthropic
from mcp import Client, StdioServerParameters

async def main():
    params = StdioServerParameters(command="python", args=["labs/projects/mcp_db_assistant/server.py"])
    async with Client(params) as mcp:                               # MCP client (one per server)
        listed = await mcp.list_tools()                              # discovery
        tools = [{"name": t.name, "description": t.description or "",
                  "input_schema": t.input_schema} for t in listed.tools]
        claude = anthropic.Anthropic()
        messages = [{"role": "user", "content": "How many open orders does customer C-1 have?"}]
        while True:
            resp = claude.messages.create(model="claude-opus-5-5", max_tokens=4000,
                                          tools=tools, messages=messages)
            if resp.stop_reason != "tool_use":
                break
            messages.append({"role": "assistant", "content": resp.content})
            results = []
            for b in resp.content:
                if b.type == "tool_use":
                    r = await mcp.call_tool(b.name, b.input)          # forward to the MCP server
                    text = "".join(getattr(c, "text", "") for c in r.content)
                    results.append({"type": "tool_result", "tool_use_id": b.id,
                                    "content": text, "is_error": bool(r.is_error)})
            messages.append({"role": "user", "content": results})
        print("".join(b.text for b in resp.content if b.type == "text"))

asyncio.run(main())
```

Note how MCP's `isError` maps directly onto the Messages API's `is_error`.

## Hands-on exercise

1. Write a `.mcp.json` for a repository that needs a GitHub server (token from env) and a local Python server.
2. Write two permission rules: allow read tools of your server, require approval for its write tool.
3. Explain in two sentences why the GitHub token must not appear in `.mcp.json`.

## Common mistakes

- Adding a team server with local/user scope and wondering why teammates lack it.
- Committing tokens in `.mcp.json` instead of `${VAR}` expansion.
- Auto-allowing all tools of a server that can write or delete.
- Connecting untrusted third-party servers to sensitive sessions.

## Exam tips

- "Teammates don't get the server" → it is in user/local scope; move it to project `.mcp.json`.
- "Keep credentials out of version control" → environment variable expansion.
- "Standard integration" → existing server; "team-specific" → custom server.

## Summary

Project-scoped MCP servers live in a checked-in `.mcp.json`; personal ones live in user/local scope. Use `${VAR}` expansion for secrets, permission rules targeting `mcp__server__tool` names for least privilege, and trusted servers only. MCP clients in your own code discover tools and forward calls, mapping `isError` to `is_error`.

**Knowledge check:** Where should a team-wide MCP server for a repository be configured? (In the repo's `.mcp.json`, project scope.)
