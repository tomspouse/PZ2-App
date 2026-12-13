"""Numbered migration runner.

Migrations live in migrations/NNNN_name.sql and run in name order. Each
file is executed as ONE script, ``BEGIN; <file>; INSERT INTO
schema_migrations ...; COMMIT;``, so the schema change and its ledger row
commit together or not at all. A migration file must therefore not carry
its own BEGIN or COMMIT. A recorded migration never runs again.
"""

import os
import sqlite3

APP_DIR = os.path.dirname(os.path.abspath(__file__))
MIGRATIONS_DIR = os.path.join(APP_DIR, "migrations")

LEDGER_DDL = """CREATE TABLE IF NOT EXISTS schema_migrations (
  name TEXT PRIMARY KEY,
  applied_at TEXT NOT NULL DEFAULT (datetime('now'))
)"""


def pending(conn: sqlite3.Connection, directory: str = MIGRATIONS_DIR) -> list[str]:
    """Names of migration files in directory not yet recorded, in order."""
    conn.execute(LEDGER_DDL)
    done = {r[0] for r in conn.execute("SELECT name FROM schema_migrations")}
    names = sorted(n for n in os.listdir(directory)
                   if n.endswith(".sql") and n[:4].isdigit())
    return [n for n in names if n not in done]


def apply(conn: sqlite3.Connection, directory: str = MIGRATIONS_DIR) -> list[str]:
    """Apply every pending migration atomically; return the names applied.

    On a failing statement the transaction is rolled back, nothing is
    recorded, and the error is raised; earlier migrations stay applied.
    """
    applied: list[str] = []
    for name in pending(conn, directory):
        with open(os.path.join(directory, name), encoding="utf-8") as f:
            body = f.read()
        escaped = name.replace("'", "''")
        script = (f"BEGIN;\n{body}\n;"
                  f"INSERT INTO schema_migrations (name) VALUES ('{escaped}');\n"
                  "COMMIT;")
        try:
            conn.executescript(script)
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        applied.append(name)
    return applied
