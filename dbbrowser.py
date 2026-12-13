"""Database Browser — a read-only window onto the database for Directors
and the Sysadmin (see TASK_db_browser.md).

Every query here runs on its OWN read-only connection (mode=ro), never the
read-write one from db.py, so even a bug in this file cannot change data.
"""

import clock
import csv
import io
import re
import sqlite3
import time

from flask import (
    Blueprint, Response, abort, g, render_template, request, url_for
)

import db
import nl2sql
from auth import current_user, roles_for, roles_required

bp = Blueprint("dbbrowser", __name__, url_prefix="/db")

DB_ROLES = ("Director", "Sysadmin")

# How the tables are grouped on the overview. Any table not listed here
# still appears, under "Other", so nothing in the database is hidden.
GROUPS = [
    ("IMS", ["guest", "price_list", "invoice", "invoice_lines",
             "category", "currency"]),
    ("RMS", ["bookings", "message", "msg_cat", "t_notifications"]),
    ("Security", ["users", "role", "link_user_role", "permissions",
                  "link_role_permission"]),
]

# Columns that are never shown anywhere in the browser.
HIDDEN_COLUMNS = {"users": {"password_hash"}}

PAGE_SIZE = 50
TRUNCATE_AT = 120   # characters shown per cell in the grid


def get_ro_db():
    """One read-only connection per request, separate from db.get_db()."""
    if "ro_db" not in g:
        g.ro_db = sqlite3.connect(f"file:{db.DB_PATH}?mode=ro", uri=True)
        clock.register(g.ro_db)
        g.ro_db.row_factory = sqlite3.Row
    return g.ro_db


@bp.teardown_app_request
def close_ro_db(exc):
    conn = g.pop("ro_db", None)
    if conn is not None:
        conn.close()


def table_names():
    """The real tables in the database — the only names ever put into SQL."""
    rows = get_ro_db().execute(
        """SELECT name FROM sqlite_master
           WHERE type = 'table' AND name NOT LIKE 'sqlite_%'
           ORDER BY name"""
    ).fetchall()
    return [r["name"] for r in rows]


def checked_table(name):
    """Return name if it is a real table, else 404."""
    if name not in table_names():
        abort(404)
    return name


def visible_columns(table):
    """Column names from PRAGMA table_info, minus any hidden ones."""
    table = checked_table(table)
    cols = get_ro_db().execute(f'PRAGMA table_info("{table}")').fetchall()
    hidden = HIDDEN_COLUMNS.get(table, set())
    return [c["name"] for c in cols if c["name"] not in hidden]


def row_count(table):
    table = checked_table(table)
    return get_ro_db().execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]


@bp.route("/")
@roles_required(*DB_ROLES)
def overview():
    real = table_names()
    groups = []
    placed = set()
    for title, names in GROUPS:
        tables = [n for n in names if n in real]
        placed.update(tables)
        groups.append((title, tables))
    others = [n for n in real if n not in placed]
    if others:
        groups.append(("Other", others))

    summary = [
        (title, [{"name": n,
                  "rows": row_count(n),
                  "columns": len(visible_columns(n))} for n in tables])
        for title, tables in groups
    ]
    can_sql = "Director" in roles_for(current_user()["id"])
    return render_template("db_overview.html", groups=summary,
                           db_path=db.DB_PATH, can_sql=can_sql)


# ------------------------------------------------------------ screen 2

def quote(name):
    """Quote an identifier that has ALREADY been checked against the real
    table / column list — this never sees raw user input."""
    return '"' + name.replace('"', '""') + '"'


def cell(value, truncate=True):
    """How one value is shown: blobs as a size, long text cut short."""
    if value is None:
        return {"text": "", "null": True}
    if isinstance(value, bytes):
        return {"text": f"[file, {len(value):,} bytes]", "blob": True}
    if isinstance(value, float):
        # 3487.0099999999998 -> 3487.01 (at most 6 decimals, no trailing 0s)
        return {"text": f"{value:.6f}".rstrip("0").rstrip(".")}
    text = str(value)
    if truncate and len(text) > TRUNCATE_AT:
        return {"text": text[:TRUNCATE_AT] + "…", "cut": True}
    return {"text": text}


def links_out(table):
    """{column: referenced_table} for foreign keys pointing at an id."""
    rows = get_ro_db().execute(
        f"PRAGMA foreign_key_list({quote(table)})").fetchall()
    real = set(table_names())
    return {r["from"]: r["table"] for r in rows
            if r["to"] == "id" and r["table"] in real}


@bp.route("/table/<name>")
@roles_required(*DB_ROLES)
def table(name):
    name = checked_table(name)
    cols = visible_columns(name)

    sort = request.args.get("sort", "")
    if sort not in cols:
        sort = ""
    desc = request.args.get("dir") == "desc"
    fcol = request.args.get("fcol", "")
    if fcol not in cols:
        fcol = cols[0] if cols else ""
    ftext = request.args.get("q", "").strip()
    try:
        page = max(1, int(request.args.get("page", 1)))
    except ValueError:
        page = 1

    where, params = "", []
    if ftext and fcol:
        escaped = (ftext.replace("\\", "\\\\")
                        .replace("%", "\\%").replace("_", "\\_"))
        where = f" WHERE CAST({quote(fcol)} AS TEXT) LIKE ? ESCAPE '\\'"
        params.append(f"%{escaped}%")

    conn = get_ro_db()
    total = conn.execute(
        f"SELECT COUNT(*) FROM {quote(name)}{where}", params).fetchone()[0]
    pages = max(1, -(-total // PAGE_SIZE))
    page = min(page, pages)

    order = (f"{quote(sort)} {'DESC' if desc else 'ASC'}, rowid"
             if sort else "rowid")
    col_sql = ", ".join(quote(c) for c in cols)
    rows = conn.execute(
        f"SELECT rowid AS _rowid_, {col_sql} FROM {quote(name)}{where}"
        f" ORDER BY {order} LIMIT ? OFFSET ?",
        params + [PAGE_SIZE, (page - 1) * PAGE_SIZE]).fetchall()

    grid = [{"rowid": r["_rowid_"], "cells": [cell(r[c]) for c in cols]}
            for r in rows]

    def link(**changes):
        args = {"sort": sort, "dir": "desc" if desc else "asc",
                "fcol": fcol, "q": ftext, "page": page}
        args.update(changes)
        args = {k: v for k, v in args.items() if v not in ("", None)}
        return url_for("dbbrowser.table", name=name, **args)

    return render_template("db_table.html", name=name, cols=cols,
                           grid=grid, total=total, page=page, pages=pages,
                           sort=sort, desc=desc, fcol=fcol, q=ftext,
                           first=(page - 1) * PAGE_SIZE + 1 if total else 0,
                           last=min(page * PAGE_SIZE, total), link=link)


@bp.route("/table/<name>/<int:row_id>")
@roles_required(*DB_ROLES)
def row(name, row_id):
    name = checked_table(name)
    cols = visible_columns(name)
    col_sql = ", ".join(quote(c) for c in cols)
    r = get_ro_db().execute(
        f"SELECT {col_sql} FROM {quote(name)} WHERE rowid = ?",
        (row_id,)).fetchone()
    if r is None:
        abort(404)
    refs = links_out(name)
    fields = []
    for c in cols:
        f = {"name": c, **cell(r[c], truncate=False)}
        if c in refs and isinstance(r[c], int):
            f["link"] = url_for("dbbrowser.row", name=refs[c], row_id=r[c])
            f["ref_table"] = refs[c]
        fields.append(f)
    return render_template("db_row.html", name=name, row_id=row_id,
                           fields=fields,
                           back=request.referrer
                           if request.referrer and "/db/table/" in request.referrer
                           else url_for("dbbrowser.table", name=name))


# ------------------------------------------------------------ screen 3
# Saved reports. Each is ONE fixed SELECT; the only user input that reaches
# SQL is a guest id, passed as a ? parameter. Add new reports here.


QUERIES = {
    "future_bookings": {
        "title": "Future bookings",
        "about": "Bookings from today onward, earliest first. Cancelled "
                 "bookings (an Airbnb cancellation email mentions the "
                 "booking code) are left out.",
        "sql": f"""
            SELECT b.check_in AS "Check-in", b.check_out AS "Check-out",
                   CAST(julianday(b.check_out) - julianday(b.check_in)
                        AS INTEGER) AS "Nights",
                   b.confirmation_code AS "Ref",
                   g.fullname AS "Guest", b.num_coming AS "Party",
                   b.suite AS "Suite", c.code AS "Cur",
                   b.guest_paid AS "Guest paid",
                   b.host_payout AS "Host payout"
            FROM bookings b
            LEFT JOIN guest g ON g.id = b.guest_id
            LEFT JOIN currency c ON c.id = b.currency_id
            WHERE b.check_in >= house_today() AND b.status <> 'cancelled'
            ORDER BY b.check_in, b.suite""",
        "numeric": {"Nights", "Party", "Guest paid", "Host payout"},
    },
    "messages_by_type": {
        "title": "Messages by notification type",
        "about": "How many messages there are of each Airbnb notification "
                 "type (t_notifications), most common first.",
        "sql": """
            SELECT m.t_notification_id AS "Type id",
                   COALESCE(t.notification_type, '(not classified)')
                       AS "Notification type",
                   COUNT(*) AS "Messages"
            FROM message m
            LEFT JOIN t_notifications t ON t.id = m.t_notification_id
            GROUP BY m.t_notification_id
            ORDER BY COUNT(*) DESC, m.t_notification_id""",
        "numeric": {"Type id", "Messages"},
    },
    "guest_history": {
        "title": "A guest's history",
        "about": "Everything for one guest — bookings and messages — in "
                 "date order.",
        "needs_guest": True,
        "sql": f"""
            SELECT b.check_in AS "Date", 'Booking' AS "What",
                   b.confirmation_code AS "Ref",
                   COALESCE(b.suite, '') || ', '
                     || CAST(julianday(b.check_out) - julianday(b.check_in)
                             AS INTEGER) || ' nights to ' || b.check_out
                     || ', party of ' || COALESCE(b.num_coming, '?')
                     || CASE WHEN b.status = 'cancelled'
                             THEN ' — CANCELLED' ELSE '' END AS "Details"
            FROM bookings b WHERE b.guest_id = :guest_id
            UNION ALL
            SELECT m.date, 'Message ' || m.direction,
                   bk.confirmation_code, m.orig_txt
            FROM message m LEFT JOIN bookings bk ON bk.id = m.booking_id
            WHERE m.guest_id = :guest_id
            ORDER BY 1, 2""",
        "numeric": set(),
    },
    "invoices_awaiting": {
        "title": "Invoices awaiting approval",
        "about": "Invoices submitted to the Duty Director and not yet "
                 "approved, oldest first.",
        "sql": """
            SELECT i.id AS "Ref", i.submitted_at AS "Submitted",
                   g.fullname AS "Guest", i.currency AS "Cur",
                   u.name AS "Raised by",
                   (SELECT COUNT(*) FROM invoice_lines l
                    WHERE l.invoice_id = i.id) AS "Lines"
            FROM invoice i
            JOIN guest g ON g.id = i.guest_id
            LEFT JOIN users u ON u.id = i.created_by
            WHERE i.status = 'submitted'
            ORDER BY i.submitted_at, i.id""",
        "numeric": {"Ref", "Lines"},
    },
    "unlinked_messages": {
        "title": "Unlinked messages, by notification type",
        "about": "Messages not linked to any booking (booking_id is empty), "
                 "counted per notification type, with the date range.",
        "sql": """
            SELECT m.t_notification_id AS "Type id",
                   COALESCE(t.notification_type, '(not classified)')
                       AS "Notification type",
                   COUNT(*) AS "Messages",
                   MIN(m.date) AS "First", MAX(m.date) AS "Latest"
            FROM message m
            LEFT JOIN t_notifications t ON t.id = m.t_notification_id
            WHERE m.booking_id IS NULL
            GROUP BY m.t_notification_id
            ORDER BY COUNT(*) DESC, m.t_notification_id""",
        "numeric": {"Type id", "Messages"},
    },
}


def guests_with_history():
    return get_ro_db().execute(
        """SELECT g.id, g.fullname,
                  (SELECT COUNT(*) FROM bookings b WHERE b.guest_id = g.id)
                    AS n_bookings,
                  (SELECT COUNT(*) FROM message m WHERE m.guest_id = g.id)
                    AS n_messages
           FROM guest g
           WHERE EXISTS (SELECT 1 FROM bookings b WHERE b.guest_id = g.id)
              OR EXISTS (SELECT 1 FROM message m WHERE m.guest_id = g.id)
           ORDER BY g.fullname COLLATE NOCASE""").fetchall()


def run_saved(key, guest_id):
    """(columns, rows) for a saved report, or None if it can't run yet."""
    q = QUERIES[key]
    params = {}
    if q.get("needs_guest"):
        if guest_id is None:
            return None
        params["guest_id"] = guest_id
    cur = get_ro_db().execute(q["sql"], params)
    cols = [d[0] for d in cur.description]
    return cols, cur.fetchall()


def chosen_report():
    key = request.args.get("q", "")
    if key and key not in QUERIES:
        abort(404)
    try:
        guest_id = int(request.args.get("guest_id", ""))
    except ValueError:
        guest_id = None
    return key, guest_id


@bp.route("/query")
@roles_required(*DB_ROLES)
def query():
    key, guest_id = chosen_report()
    result, guest_name = None, None
    if key:
        ran = run_saved(key, guest_id)
        if ran:
            cols, rows = ran
            result = {"cols": cols,
                      "numeric": QUERIES[key]["numeric"],
                      "rows": [[cell(v) for v in r] for r in rows]}
        if guest_id is not None:
            g_row = get_ro_db().execute(
                "SELECT fullname FROM guest WHERE id = ?",
                (guest_id,)).fetchone()
            guest_name = g_row["fullname"] if g_row else None
    return render_template(
        "db_query.html", queries=QUERIES, key=key, report=QUERIES.get(key),
        guest_id=guest_id, guest_name=guest_name, result=result,
        guests=guests_with_history()
        if key and QUERIES[key].get("needs_guest") else [])


@bp.route("/query.csv")
@roles_required(*DB_ROLES)
def query_csv():
    key, guest_id = chosen_report()
    if not key:
        abort(404)
    ran = run_saved(key, guest_id)
    if ran is None:
        abort(404)
    cols, rows = ran
    out = io.StringIO()
    out.write("﻿")  # so Excel opens accents correctly
    w = csv.writer(out)
    w.writerow(cols)
    for r in rows:
        w.writerow(["" if v is None else
                    f"[file, {len(v)} bytes]" if isinstance(v, bytes) else v
                    for v in r])
    name = f"pz2_{key}{'_guest' + str(guest_id) if guest_id else ''}" \
           f"_{clock.house_today()}.csv"
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition":
                             f'attachment; filename="{name}"'})


# ------------------------------------------------------------ screen 4
# Free SQL, Directors only. Layers of protection, outermost first:
#   1. politeness: one statement, starting with SELECT or WITH;
#   2. an SQLite authorizer on a dedicated connection that allows ONLY
#      reading and refuses users.password_hash outright;
#   3. the read-only connection (mode=ro) — the real guarantee;
#   4. a time limit and a 1,000-row cap so a runaway query can't hang
#      the app.

SQL_ROLES = ("Director",)
SQL_ROW_CAP = 1000
SQL_SECONDS = 5

_ALLOWED_ACTIONS = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ,
                    sqlite3.SQLITE_FUNCTION,
                    getattr(sqlite3, "SQLITE_RECURSIVE", 33)}  # WITH RECURSIVE

_COMMENTS = re.compile(r"(--[^\n]*)|(/\*.*?\*/)", re.S)

EXAMPLES = [
    ("Bookings per suite",
     "SELECT suite, COUNT(*) AS bookings, SUM(host_payout) AS payout\n"
     "FROM bookings\nGROUP BY suite\nORDER BY bookings DESC"),
    ("Guests by nationality",
     "SELECT COALESCE(nationality, '(unknown)') AS nationality,\n"
     "       COUNT(*) AS guests\nFROM guest\nGROUP BY 1\nORDER BY 2 DESC"),
    ("Latest 20 messages",
     "SELECT m.date, g.fullname, m.direction, substr(m.orig_txt, 1, 80) AS text\n"
     "FROM message m LEFT JOIN guest g ON g.id = m.guest_id\n"
     "ORDER BY m.date DESC, m.id DESC\nLIMIT 20"),
]


def _authorizer(action, arg1, arg2, dbname, source):
    if action not in _ALLOWED_ACTIONS:
        return sqlite3.SQLITE_DENY
    if (action == sqlite3.SQLITE_READ and arg1 and arg2
            and arg1.lower() == "users" and arg2.lower() == "password_hash"):
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


def sql_problem(text):
    """Why this text can't run, or None if it passes the polite check.
    (Python's sqlite3 also refuses a second statement on its own.)"""
    body = _COMMENTS.sub(" ", text).strip().rstrip(";").strip()
    if not body:
        return "Type a SELECT statement first."
    # A ';' inside quotes is fine; one outside means a second statement.
    unquoted = re.sub(r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"", "''", body)
    if ";" in unquoted:
        return "Only one statement at a time, please."
    if body.split(None, 1)[0].upper() not in ("SELECT", "WITH"):
        return ("Only SELECT (or WITH … SELECT) statements can run here — "
                "this screen can never change data.")
    return None


def run_free_sql(text):
    """(cols, rows, capped) or raises sqlite3.Error."""
    conn = sqlite3.connect(f"file:{db.DB_PATH}?mode=ro", uri=True)
    clock.register(conn)
    try:
        conn.set_authorizer(_authorizer)
        deadline = time.monotonic() + SQL_SECONDS
        conn.set_progress_handler(
            lambda: 1 if time.monotonic() > deadline else 0, 10000)
        cur = conn.execute(text)
        if cur.description is None:
            raise sqlite3.OperationalError("That statement returns no rows.")
        cols = [d[0] for d in cur.description]
        rows = cur.fetchmany(SQL_ROW_CAP + 1)
        capped = len(rows) > SQL_ROW_CAP
        return cols, rows[:SQL_ROW_CAP], capped
    finally:
        conn.close()


def friendly_error(exc):
    msg = str(exc)
    if "prohibited" in msg:   # the authorizer refused the password column
        return ("Password hashes can never be shown. If you want the users "
                "table, list the columns you need instead of using *, e.g. "
                "SELECT id, name, fullname, email FROM users")
    if "not authorized" in msg:
        return ("Not allowed: this screen can only read data "
                "(no changes, no PRAGMA, no extensions).")
    if "interrupted" in msg:
        return (f"Stopped: the query took longer than {SQL_SECONDS} seconds. "
                "Try narrowing it with WHERE or LIMIT.")
    return msg


@bp.route("/sql", methods=["GET", "POST"])
@roles_required(*SQL_ROLES)
def free_sql():
    text = request.form.get("sql", "") if request.method == "POST" else ""
    question = request.form.get("question", "").strip()
    action = request.form.get("action", "run")
    tab = "sql"
    if request.method == "GET" and request.args.get("example", "").isdigit():
        i = int(request.args["example"])
        if 0 <= i < len(EXAMPLES):
            text = EXAMPLES[i][1]
    if request.method == "GET" and request.args.get("tab") == "english":
        tab = "english"

    error, result, explanation, ask_error = None, None, None, None
    if request.method == "POST" and action == "translate":
        try:
            explanation, generated = nl2sql.translate(question, get_ro_db())
        except (nl2sql.NotReady, nl2sql.TranslateError) as exc:
            ask_error, tab = str(exc), "english"
        else:
            if generated is None:
                ask_error, tab = explanation, "english"
                explanation = None
            else:
                text = generated   # into the editor, for checking; not run
    elif request.method == "POST":
        error = sql_problem(text)
        if error is None:
            try:
                cols, rows, capped = run_free_sql(text)
            except (sqlite3.Error, sqlite3.Warning) as exc:
                error = friendly_error(exc)
            else:
                if request.form.get("csv"):
                    out = io.StringIO()
                    out.write("\ufeff")
                    w = csv.writer(out)
                    w.writerow(cols)
                    for r in rows:
                        w.writerow(["" if v is None else
                                    f"[file, {len(v)} bytes]"
                                    if isinstance(v, bytes) else v
                                    for v in r])
                    return Response(
                        out.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition":
                                 'attachment; filename="pz2_sql_'
                                 f'{clock.house_today()}.csv"'})
                result = {"cols": cols, "capped": capped,
                          "rows": [[cell(v) for v in r] for r in rows]}
    return render_template("db_sql.html", sql=text, error=error,
                           result=result, examples=EXAMPLES,
                           cap=SQL_ROW_CAP, tab=tab, question=question,
                           explanation=explanation, ask_error=ask_error,
                           ask_status=nl2sql.status())
