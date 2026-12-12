---
slug: mcp-architecture
title: Model Context Protocol (MCP) architecture
day: 6
domain: 2
objectives: ["2.4"]
subtopics: ["Model Context Protocol (MCP)", "MCP architecture", "MCP clients and servers", "MCP tools, resources and prompts", "MCP versus conventional API integrations", "Tool discovery"]
minutes: 40
last_reviewed: 2026-12-12
docs: ["https://modelcontextprotocol.io/docs/learn/architecture", "https://modelcontextprotocol.io/specification/2025-06-18", "https://code.claude.com/docs/en/mcp"]
---
## Simple explanation

Before USB, every printer, mouse and camera needed its own special port and driver. USB created **one standard plug**: any device that speaks USB works with any computer that speaks USB.

**MCP (Model Context Protocol)** is that standard plug for AI applications. A company writes **one MCP server** for its ticketing system, and *any* MCP-capable application — Claude Code, Claude Desktop, your own agent — can plug in and use it, without custom integration code for each app.

## Learn

### Why MCP exists

Without a standard, N AI apps × M systems = N×M custom integrations. With MCP: each app implements an MCP **client** once; each system exposes an MCP **server** once → N + M.

### Roles

| Role | What it is | Example |
|---|---|---|
| **Host** | The AI application the user interacts with | Claude Code, Claude Desktop, your agent app |
| **Client** | Connection manager inside the host, **one per server** | The host's connection to the "github" server |
| **Server** | Program exposing capabilities over MCP | A Python server wrapping your CRM |

### What a server can expose (primitives)

| Primitive | Controlled by | Meaning | Example |
|---|---|---|---|
| **Tools** | Model | Actions/functions the model can call | `create_ticket`, `query_orders` |
| **Resources** | Application | Readable data identified by URI | `schema://tables`, `kb://policies/refunds` |
| **Prompts** | User | Reusable templates the user can invoke | "summarise-incident" |

Resources are useful as **catalogues**: exposing "list of documentation pages" or "database schema" as a resource lets the agent see what exists without many exploratory tool calls.

### Transports

- **stdio:** host launches the server as a local subprocess (great for local tools).
- **Streamable HTTP:** server runs remotely; supports auth (OAuth) — good for shared company services.

### Discovery

On connection the client asks the server what it offers (`tools/list`, `resources/list`, `prompts/list`). The host then presents those tools to the model. In Claude Code, tools from **all connected servers are available at the same time**, named like `mcp__<server>__<tool>`.

### MCP vs conventional API integration

| | Conventional integration | MCP |
|---|---|---|
| Integration effort | Custom code per app per system | One server, reused by every MCP host |
| Discovery | Hard-coded | Dynamic (`tools/list`) |
| Tool descriptions | Written per app | Shipped by the server |
| Security/permissions | Per integration | Host permission system + server auth |

MCP does **not** replace your APIs — an MCP server usually *calls* your existing REST/SQL APIs. It is a standard **adapter layer** for AI hosts.

> **Version note:** The MCP specification is versioned by date (e.g. 2025-06-18 and later). The Python SDK's 2.x line renamed `FastMCP` to `MCPServer` (`from mcp.server.mcpserver import MCPServer`). Concepts on the exam (hosts/clients/servers, tools/resources/prompts, scopes) are unchanged.

## Real-world example

**Integrating external enterprise systems.** A company uses Jira, an internal deployment database and Confluence. Instead of writing three integrations for Claude Code and three more for its support agent:
- Jira: uses an existing community/vendor MCP server.
- Deployment DB: a custom MCP server (team-specific workflow, read-only tools).
- Confluence: MCP server exposing pages as **resources** plus a `search_pages` tool.
Both Claude Code and the internal agent connect to the same three servers.

## Architecture

```
 ┌──────────────── HOST (e.g. Claude Code) ────────────────┐
 │  Claude model                                            │
 │     ▲ tools from all servers (mcp__jira__*, mcp__db__*)  │
 │  ┌──┴───────┐   ┌──────────┐   ┌──────────┐              │
 │  │ client 1 │   │ client 2 │   │ client 3 │  one per server
 │  └────┬─────┘   └────┬─────┘   └────┬─────┘              │
 └───────┼──────────────┼──────────────┼────────────────────┘
     stdio│        HTTP │         HTTP │
   ┌──────▼─────┐ ┌─────▼──────┐ ┌─────▼───────┐
   │ deploy-db  │ │ jira (vendor)│ │ confluence │   servers: tools · resources · prompts
   │ server     │ └────────────┘ └─────────────┘
   └────┬───────┘
        ▼ existing SQL / REST APIs
```

## Python code

A minimal MCP server with the official Python SDK (2.x), exposing one tool, one resource and one prompt:

```python
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

server = MCPServer("orders")                        # name shown to hosts

ORDERS = {"5521": {"status": "delivered", "total": 98.0}}

@server.tool()
def lookup_order(order_id: str) -> dict:
    """Get status and total of ONE order by order number (digits only, e.g. '5521')."""
    if order_id not in ORDERS:
        raise ToolError(f"Order {order_id} not found")   # returned to the client as isError, message kept
    return {"order_id": order_id, **ORDERS[order_id]}

@server.resource("schema://orders")
def orders_schema() -> str:
    """Catalogue of fields so agents don't need exploratory calls."""
    return "orders(order_id TEXT, status TEXT, total REAL, delivered_at DATE)"

@server.prompt()
def summarize_order(order_id: str) -> str:
    return f"Summarise the status of order {order_id} for a customer in two sentences."

if __name__ == "__main__":
    server.run()                                     # stdio transport by default
```

The function's docstring becomes the tool description and its type hints become the input schema — so write them as carefully as any tool description.

## Hands-on exercise

Run `python labs/daily/day06_mcp_client.py`. It starts this kind of server in-process, lists tools/resources/prompts, calls `lookup_order`, triggers an error and converts the MCP tool list into Claude tool definitions. Answer: which primitive would you use to expose a 200-page policy catalogue, and why?

## Common mistakes

- Thinking MCP is a model feature — it is a protocol between hosts and servers.
- Confusing **client** (inside the host, one per server) with **server**.
- Exposing a large catalogue only through many search tool calls instead of a resource.
- Building a custom server when a maintained one already exists for a standard system.

## Exam tips

- Know host / client / server and tools / resources / prompts by heart.
- "Reduce exploratory tool calls to find what content exists" → expose a **resource** catalogue.
- Standard integration (e.g. Jira, GitHub) → prefer existing MCP servers; custom/team-specific → build your own.

## Summary

MCP standardises how AI hosts connect to external systems. Hosts run one client per server; servers expose tools (model-invoked actions), resources (application-controlled data) and prompts (user templates) over stdio or HTTP. Tools are discovered at connection time and all servers' tools are available together.

**Knowledge check:** Which MCP primitive is best for letting an agent see the list of available documentation pages without searching? (A resource.)
