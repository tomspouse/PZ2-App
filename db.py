"""Database connection helpers, shared by all parts of the app."""

import clock
import os
import sqlite3

from flask import abort, g

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("PZ2_DB", os.path.join(APP_DIR, "data", "pz2_ims.sqlite3"))


def get_db():
    """One connection per request, with foreign keys switched on."""
    if "db" not in g:
        if not os.path.exists(DB_PATH):
            abort(500, description=f"Database not found at {DB_PATH}")
        g.db = sqlite3.connect(DB_PATH)
        clock.register(g.db)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_app(app):
    app.teardown_appcontext(close_db)
