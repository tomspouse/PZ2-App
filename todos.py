"""Home Screen task list: automatic tasks worked out from the data, merged
with hand-typed to-dos (the todo table, migration_phase4_todo.sql), most
urgent first."""

from datetime import date, timedelta

from flask import Blueprint, abort, flash, redirect, request, url_for

import invoices
from auth import current_user, login_required
from db import get_db

bp = Blueprint("todos", __name__, url_prefix="/todo")

PRIORITIES = ["High", "Normal", "Low"]
RANK = {p: i for i, p in enumerate(PRIORITIES)}

CHECKIN_ROLES = {"Director", "Duty Director", "Manager", "Duty Manager",
                 "Sysadmin"}
MESSAGE_ROLES = {"Director", "Sysadmin"}
CHECKIN_DAYS = 7

# The bookings table has no "cancelled" flag. Airbnb's cancellation email
# ("Canceled: Reservation HMxxxx for ...") is in message, usually NOT linked
# to the booking, so match the confirmation code inside its text.
# Use with the bookings table aliased as b.
BOOKING_CANCELLED = """EXISTS (
    SELECT 1 FROM message cm
    JOIN t_notifications cn ON cn.id = cm.t_notification_id
    WHERE cn.notification_type = 'Cancellation'
      AND b.confirmation_code IS NOT NULL
      AND cm.orig_txt LIKE '%' || b.confirmation_code || '%')"""


def _has_table(name):
    return get_db().execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (name,)).fetchone() is not None


def _plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def auto_tasks(user, roles):
    """Tasks the app works out from the data, for this user's roles."""
    conn = get_db()
    today = date.today()
    tasks = []

    if roles & set(invoices.APPROVER_ROLES):
        n = conn.execute("SELECT COUNT(*) FROM invoice "
                         "WHERE status='submitted'").fetchone()[0]
        if n:
            tasks.append({
                "title": f"Approve {_plural(n, 'submitted invoice')}",
                "priority": "High", "due": today.isoformat(),
                "link": url_for("invoices.approvals"), "button": "APPROVALS"})

    if roles & set(invoices.CLERK_ROLES):
        n = invoices.draft_count(user["id"])
        if n:
            tasks.append({
                "title": f"Finish your {_plural(n, 'draft invoice')}",
                "priority": "Normal", "due": today.isoformat(),
                "link": url_for("invoices.drafts"),
                "button": f"CONTINUE INVOICE ({n})"})

    if roles & CHECKIN_ROLES and _has_table("bookings"):
        until = today + timedelta(days=CHECKIN_DAYS)
        not_cancelled = (f"AND NOT {BOOKING_CANCELLED}"
                         if _has_table("t_notifications") else "")
        rows = conn.execute(
            f"""SELECT b.check_in, b.check_out, b.suite, b.num_coming,
                      g.fullname
               FROM bookings b LEFT JOIN guest g ON g.id = b.guest_id
               WHERE b.check_in >= ? AND b.check_in <= ? {not_cancelled}
               ORDER BY b.check_in""",
            (today.isoformat(), until.isoformat())).fetchall()
        if rows:
            soon = (today + timedelta(days=1)).isoformat()
            details = []
            for r in rows:
                d = date.fromisoformat(r["check_in"][:10])
                details.append(
                    f"{d.strftime('%a %d %b')} — {r['fullname'] or 'unknown guest'}"
                    f"{', ' + r['suite'] if r['suite'] else ''}"
                    f"{', ' + _plural(r['num_coming'], 'guest') if r['num_coming'] else ''}")
            tasks.append({
                "title": f"Prepare for {_plural(len(rows), 'check-in')} "
                         f"in the next {CHECKIN_DAYS} days",
                "priority": "High" if rows[0]["check_in"][:10] <= soon else "Normal",
                "due": rows[0]["check_in"][:10], "details": details})

    if roles & MESSAGE_ROLES and _has_table("message"):
        n = conn.execute("SELECT COUNT(*) FROM message "
                         "WHERE booking_id IS NULL").fetchone()[0]
        if n:
            tasks.append({
                "title": f"{_plural(n, 'message')} not linked to a booking",
                "priority": "Low", "due": None})

    for t in tasks:
        t["auto"] = True
    return tasks


def open_todos():
    if not _has_table("todo"):
        return []
    rows = get_db().execute(
        """SELECT t.id, t.title, t.priority, t.due_date, t.assigned_to,
                  a.name AS assignee, c.name AS creator
           FROM todo t
           LEFT JOIN users a ON a.id = t.assigned_to
           LEFT JOIN users c ON c.id = t.created_by
           WHERE t.done_at IS NULL""").fetchall()
    return [{"id": r["id"], "title": r["title"], "priority": r["priority"],
             "due": r["due_date"], "assignee": r["assignee"],
             "creator": r["creator"], "auto": False} for r in rows]


def recently_done(limit=5):
    if not _has_table("todo"):
        return []
    return get_db().execute(
        """SELECT t.id, t.title, d.name AS done_by_name, t.done_at
           FROM todo t LEFT JOIN users d ON d.id = t.done_by
           WHERE t.done_at >= datetime('now', '-1 day')
           ORDER BY t.done_at DESC LIMIT ?""", (limit,)).fetchall()


def task_list(user, roles):
    """Everything to do, most urgent first: by priority, then due date
    (no date last), automatic tasks before typed ones on a tie."""
    tasks = auto_tasks(user, roles) + open_todos()
    today = date.today().isoformat()
    for t in tasks:
        t["overdue"] = bool(t["due"] and t["due"] < today)
    tasks.sort(key=lambda t: (RANK[t["priority"]], t["due"] or "9999",
                              not t["auto"], t.get("id", 0)))
    return tasks


def active_users():
    return get_db().execute(
        """SELECT id, name FROM users
           WHERE deactivated_at IS NULL
             AND id IN (SELECT user_id FROM link_user_role)
           ORDER BY name""").fetchall()


@bp.route("/add", methods=["POST"])
@login_required
def add():
    user = current_user()
    title = request.form.get("title", "").strip()
    priority = request.form.get("priority", "Normal")
    due = request.form.get("due_date", "").strip() or None
    assigned = request.form.get("assigned_to", "").strip() or None
    if not title:
        flash("Type what needs doing before adding the task.")
    elif priority not in PRIORITIES:
        flash("Pick a priority: High, Normal or Low.")
    else:
        if due:
            try:
                due = date.fromisoformat(due).isoformat()
            except ValueError:
                due = None
        if assigned and not assigned.isdigit():
            assigned = None
        conn = get_db()
        conn.execute(
            """INSERT INTO todo (title, priority, due_date, assigned_to,
                                 created_by) VALUES (?, ?, ?, ?, ?)""",
            (title, priority, due, assigned, user["id"]))
        conn.commit()
    return redirect(url_for("home"))


@bp.route("/<int:todo_id>/done", methods=["POST"])
@login_required
def done(todo_id):
    conn = get_db()
    conn.execute("UPDATE todo SET done_at = datetime('now'), done_by = ? "
                 "WHERE id = ? AND done_at IS NULL",
                 (current_user()["id"], todo_id))
    conn.commit()
    return redirect(url_for("home"))


UNDO_ANY_ROLES = {"Director", "Sysadmin"}


@bp.route("/<int:todo_id>/undo", methods=["POST"])
@login_required
def undo(todo_id):
    """Reopen a done task: allowed for whoever completed it, whoever
    created it, or a Director / Sysadmin."""
    from auth import roles_for
    user = current_user()
    conn = get_db()
    row = conn.execute("SELECT created_by, done_by FROM todo WHERE id = ?",
                       (todo_id,)).fetchone()
    if row is None:
        abort(404)
    if (user["id"] not in (row["created_by"], row["done_by"])
            and not set(roles_for(user["id"])) & UNDO_ANY_ROLES):
        abort(403)
    conn.execute("UPDATE todo SET done_at = NULL, done_by = NULL "
                 "WHERE id = ?", (todo_id,))
    conn.commit()
    return redirect(url_for("home"))
