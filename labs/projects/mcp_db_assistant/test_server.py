"""In-process tests for the MCP server (no model, no network). Run: python -m pytest -q"""
import asyncio
import json
import os

import pytest
from mcp import Client

import seed_db


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    db = tmp_path_factory.mktemp("db") / "support.db"
    seed_db.seed(db)
    import server as srv
    srv.DB = db
    return srv.server


def call(server, name, args):
    async def go():
        async with Client(server) as c:
            return await c.call_tool(name, args)
    return asyncio.run(go())


def body(r):
    return json.loads(r.content[0].text)


def test_lists_primitives(server):
    async def go():
        async with Client(server) as c:
            tools = {t.name for t in (await c.list_tools()).tools}
            res = [str(r.uri) for r in (await c.list_resources()).resources]
            prompts = [p.name for p in (await c.list_prompts()).prompts]
            schema = (await c.read_resource("schema://support")).contents[0].text
            return tools, res, prompts, schema
    tools, res, prompts, schema = asyncio.run(go())
    assert tools == {"find_customer", "list_orders", "run_readonly_query"}
    assert res == ["schema://support"] and prompts == ["account_review"] and "CREATE TABLE orders" in schema


def test_find_customer_and_empty_result(server):
    assert body(call(server, "find_customer", {"email": "ana@acme.com"}))["id"] == "C-1"
    r = call(server, "find_customer", {"email": "nobody@acme.com"})
    assert not r.is_error and body(r) == {"found": False}          # empty is not an error


def test_validation_errors_are_is_error_with_message(server):
    r = call(server, "find_customer", {"email": "not-an-email"})
    assert r.is_error and "ask the user for their email" in r.content[0].text
    r = call(server, "list_orders", {"customer_id": "C-1", "status": "lost"})
    assert r.is_error and "status must be one of" in r.content[0].text


def test_list_orders_filters(server):
    data = body(call(server, "list_orders", {"customer_id": "C-1", "status": "open"}))
    assert data["count"] == 2 and {o["id"] for o in data["orders"]} == {"O-100", "O-101"}


@pytest.mark.parametrize("sql", ["DELETE FROM orders", "SELECT 1; DROP TABLE orders",
                                 "UPDATE customers SET tier='platinum'"])
def test_writes_are_rejected(server, sql):
    r = call(server, "run_readonly_query", {"sql": sql})
    assert r.is_error and "single SELECT" in r.content[0].text


def test_readonly_query_and_bad_sql(server):
    ok = body(call(server, "run_readonly_query", {"sql": "SELECT tier, COUNT(*) AS n FROM customers GROUP BY tier"}))
    assert ok["columns"] == ["tier", "n"] and len(ok["rows"]) == 3
    bad = call(server, "run_readonly_query", {"sql": "SELECT * FROM invoices"})
    assert bad.is_error and "schema://support" in bad.content[0].text


def test_mcp_json_uses_env_expansion_not_secrets():
    cfg = json.load(open(os.path.join(os.path.dirname(__file__), ".mcp.json"), encoding="utf-8"))
    s = cfg["mcpServers"]["support-db"]
    assert s["command"] in ("python3", "python", "py") and "${SUPPORT_DB" in s["env"]["SUPPORT_DB"]
