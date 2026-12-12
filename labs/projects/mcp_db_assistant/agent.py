"""Project 3 — a Claude agent that uses the MCP server through an MCP client (stdio).

Run:  python agent.py "How many open orders does ana@acme.com have?" [--offline]
This is what Claude Code does for you when the server is in .mcp.json.
"""
import asyncio
import json
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.lab import MODEL, final_text, get_client, text, tool_call, tool_results, turn_count  # noqa: E402

HERE = Path(__file__).resolve().parent


def script(kw):                                     # offline stand-in for the model
    n, res = turn_count(kw), tool_results(kw)
    if n == 0:
        return [tool_call("find_customer", email="ana@acme.com")]
    if n == 1:
        cid = json.loads(res[0]["content"])["id"]
        return [tool_call("list_orders", customer_id=cid, status="open")]
    data = json.loads(res[0]["content"])
    return [text(f"{data['customer_id']} has {data['count']} open orders: " +
                 ", ".join(f"{o['id']} (${o['total_usd']})" for o in data["orders"]))]


async def ask(question: str, argv: list[str]) -> str:
    params = StdioServerParameters(command=sys.executable, args=[str(HERE / "server.py")])
    claude = get_client(script, argv)
    async with Client(params) as mcp:                                 # one MCP client per server
        listed = await mcp.list_tools()
        tools = [{"name": t.name, "description": t.description or "", "input_schema": t.input_schema}
                 for t in listed.tools]
        messages = [{"role": "user", "content": question}]
        for _ in range(10):
            resp = claude.messages.create(model=MODEL, max_tokens=4000, tools=tools, messages=messages)
            if resp.stop_reason != "tool_use":
                return final_text(resp)
            messages.append({"role": "assistant", "content": resp.content})
            results = []
            for b in resp.content:
                if b.type == "tool_use":
                    r = await mcp.call_tool(b.name, b.input)          # forward to the MCP server
                    out = "".join(getattr(c, "text", "") for c in r.content)
                    print(f"  {b.name}({b.input}) -> {'ERROR ' if r.is_error else ''}{' '.join(out.split())[:110]}")
                    results.append({"type": "tool_result", "tool_use_id": b.id, "content": out,
                                    "is_error": bool(r.is_error)})
            messages.append({"role": "user", "content": results})
    raise RuntimeError("iteration cap")


if __name__ == "__main__":
    q = next((a for a in sys.argv[1:] if not a.startswith("--")), "How many open orders does ana@acme.com have?")
    if not (HERE / "support.db").exists():
        raise SystemExit("Run `python seed_db.py` first")
    print(asyncio.run(ask(q, sys.argv)))
