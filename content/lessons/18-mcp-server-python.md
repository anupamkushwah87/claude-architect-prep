---
slug: mcp-server-python
title: Building an MCP server in Python (hands-on)
day: 7
domain: 2
objectives: ["2.4", "2.1", "2.2"]
subtopics: ["MCP server implementation using Python", "Database queries via MCP", "Read-only safety", "Resources as catalogues", "Testing MCP servers in-process"]
minutes: 45
last_reviewed: 2026-12-12
docs: ["https://modelcontextprotocol.io/docs/develop/build-server", "https://github.com/modelcontextprotocol/python-sdk"]
---
## Simple explanation

Building an MCP server is like opening a **service window** in a wall. Behind the wall is your database. In front is any AI application. You decide exactly which requests the window accepts ("look up customer", "list open orders"), what each request form looks like, and what the window says when a request is wrong. Nobody gets to climb through the window and roam around your database.

## Learn

### Design steps

1. **Pick capabilities by user task**, not by table: "find customer", "list orders for customer", "order details" — not "SELECT anything".
2. **Write tool docstrings as descriptions:** purpose, input formats, examples, boundaries.
3. **Validate inputs and return structured errors** (validation / not_found / permission).
4. **Read-only by default:** use a read-only DB connection; if you offer ad-hoc SQL, allow only single `SELECT` statements with a row limit.
5. **Expose a schema/catalogue resource** so the agent knows what exists.
6. **Trim outputs** to useful columns; cap row counts.
7. **Test in-process** with the MCP client before connecting to Claude Code.

### Raising errors in MCP tools

With the Python SDK (mcp 2.x), raising `ToolError` (from `mcp.server.mcpserver.exceptions`) inside a tool function produces a tool result with `isError: true` that **includes your message**. Any other exception also becomes `isError: true`, but its message is replaced by a generic "Error executing tool …" so internals don't leak — so raise `ToolError` deliberately, with an actionable message: what was wrong and what to do instead.

> **Version note:** verified against `mcp` 2.3.0, where `FastMCP` was renamed `MCPServer`. Older 1.x tutorials import `FastMCP` from `mcp.server.fastmcp`.

### Security checklist for database servers

| Risk | Mitigation |
|---|---|
| SQL injection via arguments | Parameterised queries; never string-format user input into SQL |
| Destructive statements | Read-only connection + statement allow-list |
| Data exfiltration | Column allow-lists; row limits; mask PII |
| Prompt injection from data | Treat returned text as data; keep tool outputs structured |

## Real-world example

**MCP-based enterprise database assistant.** A support operations team wants Claude Code and their internal support agent to answer questions like "Which enterprise customers have more than 3 open P1 tickets?" The MCP server exposes `find_customer`, `list_open_tickets`, `run_readonly_query` (SELECT only, 200-row cap) and a `schema://support` resource. Because the schema resource is available, the agent writes correct SQL on the first try instead of making exploratory calls.

## Architecture

```
 Claude Code / agent ──MCP (stdio)──▶ server.py
                                        ├─ tool find_customer(email|name)      ┐
                                        ├─ tool list_open_tickets(customer_id) ├─ parameterised SQL
                                        ├─ tool run_readonly_query(sql)        ┘  SELECT-only, LIMIT
                                        ├─ resource schema://support (catalogue)
                                        └─ prompt triage_customer(customer_id)
                                                 │ read-only connection
                                                 ▼
                                             SQLite / Postgres
```

## Python code

Excerpt of `labs/projects/mcp_db_assistant/server.py` (full, tested version in the project):

```python
import re
import sqlite3
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

server = MCPServer("support-db", instructions="Read-only access to the support database.")
DB = "support.db"

def ro_conn():
    return sqlite3.connect(f"file:{DB}?mode=ro", uri=True)        # read-only at the driver level

@server.tool()
def find_customer(email: str) -> dict:
    """Find ONE customer by exact email (e.g. 'ana@acme.com'). Returns id, name, tier.
    Use before other tools when you only know the email. Not for searching by company."""
    if "@" not in email:
        raise ToolError("validation: email must contain '@' — ask the user for their email")
    with ro_conn() as c:
        row = c.execute("SELECT id, name, tier FROM customers WHERE email = ?", (email,)).fetchone()
    if row is None:
        return {"found": False}                                     # valid empty result, not an error
    return {"found": True, "id": row[0], "name": row[1], "tier": row[2]}

SELECT_ONLY = re.compile(r"^\s*select\b", re.I)

@server.tool()
def run_readonly_query(sql: str) -> dict:
    """Run ONE read-only SELECT (max 200 rows). Read schema://support first for table names."""
    if not SELECT_ONLY.match(sql) or ";" in sql.strip().rstrip(";"):
        raise ToolError("validation: only a single SELECT statement is allowed")
    with ro_conn() as c:
        cur = c.execute(f"SELECT * FROM ({sql.rstrip(';')}) LIMIT 200")
        cols = [d[0] for d in cur.description]
        return {"columns": cols, "rows": cur.fetchall()}

@server.resource("schema://support")
def schema() -> str:
    """Tables and columns available to queries."""
    with ro_conn() as c:
        return "\n".join(r[0] for r in c.execute("SELECT sql FROM sqlite_master WHERE type='table'"))

if __name__ == "__main__":
    server.run()
```

Testing it without any AI involved — the MCP `Client` can connect to a server object in-process:

```python
import asyncio
from mcp import Client
from server import server

async def test():
    async with Client(server) as c:
        print([t.name for t in (await c.list_tools()).tools])
        r = await c.call_tool("find_customer", {"email": "not-an-email"})
        assert r.is_error            # Python attribute; serialised on the wire as "isError"
asyncio.run(test())
```

## Hands-on exercise

Project 3 (`labs/projects/mcp_db_assistant`):
1. `python seed_db.py` then `python -m pytest test_server.py -q`.
2. Add a `list_open_tickets(customer_id, priority=None)` tool with validation and a structured empty result.
3. Add the server to a test repository's `.mcp.json` and run `claude mcp list`.

## Common mistakes

- Exposing an unrestricted `execute_sql` tool on a read-write connection.
- Treating "customer not found" as an error rather than an empty result (or vice-versa).
- Docstrings that say only "Find customer" — they *are* the tool descriptions.
- Returning every column, including PII the agent does not need.

## Exam tips

- Expect questions where a resource catalogue reduces exploratory calls.
- Expect questions where a constrained tool (validated, read-only, limited) beats a generic one.
- `isError` in MCP is the signal that lets the agent recover.

## Summary

A good MCP server exposes task-shaped, well-described tools, validates inputs, returns structured errors via `isError`, keeps database access read-only and parameterised, and offers resources as catalogues. Test it in-process with the MCP client before connecting it to Claude Code or an agent.

**Knowledge check:** Why expose the database schema as a resource? (So the agent can see what tables exist without exploratory calls, improving first-try query accuracy.)
