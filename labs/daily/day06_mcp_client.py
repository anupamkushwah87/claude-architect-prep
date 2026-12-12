"""Day 6 lab — talk to an MCP server from Python (mcp SDK 2.x; fully offline).

Run:  python labs/daily/day06_mcp_client.py

Starts a small MCP server IN-PROCESS, then as a client: lists tools/resources/prompts, reads a
resource, renders a prompt, calls a tool (success and error) and converts the MCP tool list into
Claude tool definitions — exactly what a host such as Claude Code does for you.

Version note: mcp 2.x renamed FastMCP -> MCPServer (mcp.server.mcpserver). Raise ToolError to
return an isError result whose message reaches the model.
"""
import asyncio
import json

from mcp import Client
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

server = MCPServer("orders")
ORDERS = {"5521": {"status": "delivered", "total": 98.0}, "5522": {"status": "shipped", "total": 19.0}}


@server.tool()
def lookup_order(order_id: str) -> dict:
    """Get status and total of ONE order by order number (digits only, e.g. '5521')."""
    if not order_id.isdigit():
        raise ToolError("validation: order_id must be digits only, e.g. '5521'")
    if order_id not in ORDERS:
        raise ToolError(f"not_found: order {order_id} does not exist; ask the customer to re-check")
    return {"order_id": order_id, **ORDERS[order_id]}


@server.resource("schema://orders")
def orders_schema() -> str:
    """Catalogue of order fields, so agents need no exploratory calls."""
    return "orders(order_id TEXT digits, status TEXT in [pending, shipped, delivered], total REAL USD)"


@server.prompt()
def summarise_order(order_id: str) -> str:
    """Reusable prompt template exposed by the server."""
    return f"Look up order {order_id} with lookup_order and summarise its status for a customer in two sentences."


def to_claude_tools(listed) -> list[dict]:
    """MCP tool list -> Messages API `tools` parameter."""
    return [{"name": t.name, "description": t.description or "", "input_schema": t.input_schema} for t in listed.tools]


async def main() -> None:
    async with Client(server) as c:                                    # in-process connection
        tools = await c.list_tools()
        print("tools:    ", [t.name for t in tools.tools])
        print("resources:", [str(r.uri) for r in (await c.list_resources()).resources])
        print("prompts:  ", [p.name for p in (await c.list_prompts()).prompts])

        res = await c.read_resource("schema://orders")
        print("\nresource schema://orders ->", res.contents[0].text)

        prompt = await c.get_prompt("summarise_order", {"order_id": "5521"})
        print("prompt summarise_order ->", prompt.messages[0].content.text)

        ok = await c.call_tool("lookup_order", {"order_id": "5521"})
        print("\ncall ok    -> is_error =", ok.is_error, "|", ok.content[0].text)
        bad = await c.call_tool("lookup_order", {"order_id": "abc"})
        print("call error -> is_error =", bad.is_error, "|", bad.content[0].text)
        assert not ok.is_error and bad.is_error and "digits" in bad.content[0].text

        print("\nClaude tool definitions:")
        print(json.dumps(to_claude_tools(tools), indent=1))


if __name__ == "__main__":
    asyncio.run(main())
