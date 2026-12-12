# Project 3 — MCP-Based Enterprise Database Assistant

## Business problem
Support engineers answer account questions by asking a DBA to run SQL. The company wants Claude (in Claude Code
and in a custom agent) to answer these questions directly — **without** any chance of modifying data and without
sharing database credentials in prompts or repositories.

## Requirements
- Expose customer/order data through an MCP server usable by Claude Code and by any MCP-capable agent.
- Read-only by construction (read-only connection + SELECT-only validation), parameterised queries, row limits.
- Task-shaped tools with clear descriptions; a schema **resource** so agents don't explore blindly; a reusable **prompt**.
- Structured, actionable errors (`isError`) and valid empty results.
- Team-shared configuration in `.mcp.json` with no secrets.

## Architecture
```
 Claude Code / agent.py (MCP host)
        │  MCP client (stdio)
        ▼
 server.py  ── tools: find_customer, list_orders, run_readonly_query
            ── resource: schema://support
            ── prompt: account_review
        │  sqlite3 "file:support.db?mode=ro"  (read-only at driver level)
        ▼
 support.db (created by seed_db.py; in production: a read-only DB role/replica)
```

## Components
| File | Purpose |
|---|---|
| `server.py` | MCP server (`MCPServer` from mcp 2.x); `ToolError` gives the model actionable messages |
| `seed_db.py` | Creates the demo SQLite database |
| `agent.py` | Messages API agent loop that discovers the server's tools over stdio and forwards calls |
| `.mcp.json` | Project-scope configuration for Claude Code (env-var expansion, no secrets) |
| `test_server.py` | In-process tests with `mcp.Client(server)` — no model, no network |

## Installation
```bash
pip install -r ../../requirements.txt
python seed_db.py
```

## Configuration
- `SUPPORT_DB` — path to the database (default: `support.db` next to `server.py`).
- Claude Code: copy `.mcp.json` to the root of the repository you open in Claude Code (paths in it are relative to the
  `claude-architect-prep` root). Claude Code asks you to approve project servers the first time. Check with `claude mcp list` or `/mcp`.
- Alternative: `claude mcp add support-db --scope project -- python3 labs/projects/mcp_db_assistant/server.py`.
- Credentials for `agent.py` online: `ant auth login` (or `ANTHROPIC_API_KEY`). The database itself needs no secret here; in production
  put a read-only connection string in an environment variable and reference it as `${DB_URL}` in `.mcp.json`.

## Running
```bash
python agent.py "How many open orders does ana@acme.com have?" --offline
python agent.py "Which customers are platinum?"        # real model chooses run_readonly_query after reading the schema
```

## Sample input and output
```
$ python agent.py --offline
  find_customer({'email': 'ana@acme.com'}) -> { "found": true, "id": "C-1", "name": "Ana Silva", "tier": "gold" }
  list_orders({'customer_id': 'C-1', 'status': 'open'}) -> { "customer_id": "C-1", "count": 2, ...
C-1 has 2 open orders: O-101 ($45.5), O-100 ($120.0)
```
Error example: `find_customer(email="ana")` → `isError: true`, text `"... validation: email must contain '@' — ask the user for their email"`.

## Testing
```bash
python -m pytest -q     # 9 tests: primitives, empty vs error, validation messages, write rejection, bad SQL, .mcp.json hygiene
```

## Troubleshooting
| Symptom | Fix |
|---|---|
| `unavailable: database not initialised` | Run `python seed_db.py` or set `SUPPORT_DB` |
| `ModuleNotFoundError: mcp.server.fastmcp` | mcp 2.x renamed it: `from mcp.server.mcpserver import MCPServer` |
| Error text is just "Error executing tool …" | Raise `ToolError("…")`; other exceptions are masked on purpose |
| Claude Code doesn't show the server | `.mcp.json` must be at the repo root; approve it; check `/mcp` |
| Tools named `mcp__support-db__…` in permission rules | That prefix is how Claude Code namespaces MCP tools |

## Exam objectives covered
2.1 tool interface design · 2.2 structured errors · 2.3 tool distribution (read-only scope) · 2.4 MCP integration
