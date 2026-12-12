"""Create the demo SQLite database (support.db) used by the MCP server. Run: python seed_db.py"""
import os
import sqlite3
from pathlib import Path

DB = Path(os.environ.get("SUPPORT_DB", Path(__file__).with_name("support.db")))

SCHEMA = """
CREATE TABLE customers (id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
                        tier TEXT NOT NULL CHECK (tier IN ('standard','gold','platinum')));
CREATE TABLE orders (id TEXT PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers(id),
                     status TEXT NOT NULL CHECK (status IN ('open','shipped','delivered','cancelled')),
                     total_usd REAL NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE tickets (id TEXT PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers(id),
                      priority TEXT NOT NULL CHECK (priority IN ('low','normal','high')),
                      status TEXT NOT NULL CHECK (status IN ('open','closed')), subject TEXT NOT NULL);
"""
CUSTOMERS = [("C-1", "ana@acme.com", "Ana Silva", "gold"), ("C-2", "bob@acme.com", "Bob Chen", "standard"),
             ("C-3", "carla@globex.com", "Carla Ruiz", "platinum")]
ORDERS = [("O-100", "C-1", "open", 120.0, "2026-12-01"), ("O-101", "C-1", "open", 45.5, "2026-12-05"),
          ("O-102", "C-1", "delivered", 310.0, "2026-11-02"), ("O-103", "C-2", "shipped", 89.9, "2026-12-07"),
          ("O-104", "C-3", "cancelled", 999.0, "2026-10-11")]
TICKETS = [("T-1", "C-1", "high", "open", "Double charge on O-101"), ("T-2", "C-2", "low", "closed", "Change address"),
           ("T-3", "C-1", "normal", "open", "Invoice copy request")]


def seed(path: Path = DB) -> Path:
    path.unlink(missing_ok=True)
    with sqlite3.connect(path) as c:
        c.executescript(SCHEMA)
        c.executemany("INSERT INTO customers VALUES (?,?,?,?)", CUSTOMERS)
        c.executemany("INSERT INTO orders VALUES (?,?,?,?,?)", ORDERS)
        c.executemany("INSERT INTO tickets VALUES (?,?,?,?,?)", TICKETS)
    return path


if __name__ == "__main__":
    print("created", seed())
