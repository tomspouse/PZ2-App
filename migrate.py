"""Numbered migration runner.

Migrations live in migrations/NNNN_name.sql and run in name order. Each
file is executed as ONE script, ``BEGIN; <file>; INSERT INTO
schema_migrations ...; COMMIT;``, so the schema change and its ledger row
commit together or not at all. A migration file must therefore not carry
its own BEGIN or COMMIT. A recorded migration never runs again.

SQLite has no ``ALTER TABLE ... ADD COLUMN IF NOT EXISTS``; the runner
provides it. Before a file runs, each such statement is dropped when the
column already exists and otherwise rewritten to a plain ADD COLUMN. The
check reads the schema as it stands before the file runs, so a file must not
both create a table and add a column to it this way. A plain ADD COLUMN of
an existing column still fails, as SQLite intends.
"""

import os
import re
import sqlite3

APP_DIR = os.path.dirname(os.path.abspath(__file__))
MIGRATIONS_DIR = os.path.join(APP_DIR, "migrations")

LEDGER_DDL = """CREATE TABLE IF NOT EXISTS schema_migrations (
  name TEXT PRIMARY KEY,
  applied_at TEXT NOT NULL DEFAULT (datetime('now'))
)"""


ADD_COLUMN_IF_NOT_EXISTS = re.compile(
    r"^[ \t]*ALTER[ \t]+TABLE[ \t]+(\w+)[ \t]+ADD[ \t]+COLUMN[ \t]+"
    r"IF[ \t]+NOT[ \t]+EXISTS[ \t]+(\w+)([^;]*);",
    re.IGNORECASE | re.MULTILINE)


def resolve_add_column(conn: sqlite3.Connection, body: str) -> str:
    """Apply ADD COLUMN IF NOT EXISTS against the current schema.

    Only statements that start a line are touched, so a comment that quotes
    the syntax is left alone.
    """
    def replace(m: re.Match) -> str:
        table, column, rest = m.group(1), m.group(2), m.group(3)
        existing = {r[1].lower() for r in conn.execute(
            "SELECT * FROM pragma_table_info(?)", (table,))}
        if column.lower() in existing:
            return ""  # nothing left behind: safe inside any comment or line
        return f"ALTER TABLE {table} ADD COLUMN {column}{rest};"
    return ADD_COLUMN_IF_NOT_EXISTS.sub(replace, body)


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
            body = resolve_add_column(conn, f.read())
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
