"""Project 3 — MCP server exposing a support database READ-ONLY (Python MCP SDK 2.x).

Run as a stdio server:   python server.py        (Claude Code starts it via .mcp.json)
Test in-process:         python -m pytest -q
"""
import os
import re
import sqlite3
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

DB = Path(os.environ.get("SUPPORT_DB", Path(__file__).with_name("support.db")))
server = MCPServer("support-db", instructions="Read-only access to the support database. Read schema://support before writing SQL.")

STATUSES = ("open", "shipped", "delivered", "cancelled")
SELECT_ONLY = re.compile(r"^\s*select\b", re.I)


def ro_conn() -> sqlite3.Connection:
    if not DB.exists():
        raise ToolError("unavailable: database not initialised — run `python seed_db.py`")
    return sqlite3.connect(Path(DB).resolve().as_uri() + "?mode=ro", uri=True)          # read-only at the driver level


@server.tool()
def find_customer(email: str) -> dict:
    """Find ONE customer by exact email (e.g. 'ana@acme.com'). Returns id, name, tier.
    Use first when you only know the email. Not for searching by company or name."""
    if "@" not in email:
        raise ToolError("validation: email must contain '@' — ask the user for their email")
    with ro_conn() as c:
        row = c.execute("SELECT id, name, tier FROM customers WHERE email = ?", (email.lower(),)).fetchone()
    if row is None:
        return {"found": False}                                       # valid empty result, not an error
    return {"found": True, "id": row[0], "name": row[1], "tier": row[2]}


@server.tool()
def list_orders(customer_id: str, status: str | None = None) -> dict:
    """List a customer's orders (id, status, total_usd, created_at), newest first.
    customer_id looks like 'C-1' (get it from find_customer). Optional status: open, shipped, delivered, cancelled."""
    if not re.fullmatch(r"C-\d+", customer_id):
        raise ToolError("validation: customer_id must look like 'C-1'; call find_customer first")
    if status is not None and status not in STATUSES:
        raise ToolError(f"validation: status must be one of {', '.join(STATUSES)}")
    sql = "SELECT id, status, total_usd, created_at FROM orders WHERE customer_id = ?"
    args: list = [customer_id]
    if status:
        sql += " AND status = ?"
        args.append(status)
    with ro_conn() as c:
        rows = c.execute(sql + " ORDER BY created_at DESC", args).fetchall()
    return {"customer_id": customer_id, "count": len(rows),
            "orders": [dict(zip(("id", "status", "total_usd", "created_at"), r)) for r in rows]}


@server.tool()
def run_readonly_query(sql: str) -> dict:
    """Run ONE read-only SELECT (max 200 rows) for questions the other tools can't answer.
    Read the schema://support resource first for table and column names."""
    if not SELECT_ONLY.match(sql) or ";" in sql.strip().rstrip(";"):
        raise ToolError("validation: only a single SELECT statement is allowed")
    try:
        with ro_conn() as c:
            cur = c.execute(f"SELECT * FROM ({sql.rstrip(';')}) LIMIT 200")
            cols = [d[0] for d in cur.description]
            return {"columns": cols, "rows": [list(r) for r in cur.fetchall()]}
    except sqlite3.Error as e:                                        # bad SQL -> actionable error
        raise ToolError(f"validation: SQL error '{e}'; check names in schema://support") from e


@server.resource("schema://support")
def schema() -> str:
    """Tables and columns available to queries."""
    with ro_conn() as c:
        return "\n".join(r[0] for r in c.execute("SELECT sql FROM sqlite_master WHERE type='table'"))


@server.prompt()
def account_review(email: str) -> str:
    """Template: review a customer's account status."""
    return (f"Find the customer with email {email}, list their open orders and summarise their account "
            "in three bullet points. Use only data returned by the tools.")


if __name__ == "__main__":
    server.run()                                                      # stdio transport by default
