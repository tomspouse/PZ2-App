"""
PZ2 IMS — Phase 2: everything from stage 1 (login, first-login password,
role-aware Home Screen) plus the Guest and Price-List entry, edit and
search screens.

Start with:   python3 app.py     then browse to http://localhost:5001
"""

import os
import secrets

from flask import (
    Flask, flash, redirect, render_template, request, session, url_for
)
from werkzeug.security import check_password_hash, generate_password_hash

import auth
import db
import dbbrowser
import guests
import invoices
import pricelist
import todos

APP_DIR = os.path.dirname(os.path.abspath(__file__))
INSTANCE_DIR = os.path.join(APP_DIR, "instance")
SECRET_FILE = os.path.join(INSTANCE_DIR, "secret_key")

MIN_PASSWORD_LENGTH = 8


def _load_secret_key():
    os.makedirs(INSTANCE_DIR, exist_ok=True)
    if not os.path.exists(SECRET_FILE):
        with open(SECRET_FILE, "w") as f:
            f.write(secrets.token_hex(32))
        os.chmod(SECRET_FILE, 0o600)
    with open(SECRET_FILE) as f:
        return f.read().strip()


app = Flask(__name__)
app.secret_key = _load_secret_key()
db.init_app(app)
app.register_blueprint(guests.bp)
app.register_blueprint(pricelist.bp)
app.register_blueprint(invoices.bp)
app.register_blueprint(dbbrowser.bp)
app.register_blueprint(todos.bp)

# ---------------------------------------------------------------------------
# App sections, shown as the menu bar on every page (base.html). Sections
# with an endpoint are live; the rest are placeholders for later phases and
# are not shown. Role names must match role.description.
# ---------------------------------------------------------------------------

SECTIONS = [
    {
        "title": "New invoice",
        "menu": "New invoice",
        "blurb": "Raise a new invoice for a guest.",
        "roles": {"Invoice Clerk", "Director", "Duty Director", "Sysadmin"},
        "endpoint": "invoices.new",
    },
    {
        "title": "Guests",
        "menu": "Guests",
        "blurb": "Find a guest, add a new one, or update their details.",
        "roles": {"Invoice Clerk", "Director", "Sysadmin"},
        "endpoint": "guests.search",
    },
    {
        "title": "Price list & menu",
        "menu": "Price list",
        "blurb": "Browse the price list, add or update items.",
        "roles": {"Chef", "Manager", "Duty Manager", "Director", "Sysadmin"},
        "endpoint": "pricelist.search",
    },
    {
        "title": "Approvals",
        "menu": "Approvals",
        "blurb": "Submitted invoices awaiting the Duty Director.",
        "roles": {"Duty Director", "Director", "Sysadmin"},
        "endpoint": "invoices.approvals",
    },
    {
        "title": "Reports",
        "blurb": "Sales and activity reports.",
        "roles": {"Director", "Manager", "Duty Manager", "Sysadmin"},
        "endpoint": None,
    },
    {
        "title": "Database",
        "menu": "Database",
        "blurb": "Look inside the database: tables, rows and saved reports. Read-only.",
        "roles": {"Director", "Sysadmin"},
        "endpoint": "dbbrowser.overview",
    },
    {
        "title": "User admin",
        "blurb": "Manage users, roles and passwords.",
        "roles": {"Sysadmin", "Director"},
        "endpoint": None,
    },
]


@app.errorhandler(403)
def forbidden(exc):
    return render_template("forbidden.html"), 403


@app.route("/login", methods=["GET", "POST"])
def login():
    if auth.current_user() is not None:
        return redirect(url_for("home"))
    if request.method == "POST":
        name = request.form.get("name", "")
        password = request.form.get("password", "")
        user = get_user_by_name(name)
        if user is None:
            flash("That name isn't recognised. Check the spelling and try again.")
        elif user["password_hash"] is None:
            session.clear()
            session["pending_user_id"] = user["id"]
            return redirect(url_for("set_password"))
        elif check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            return redirect(url_for("home"))
        else:
            flash("Wrong password. Try again.")
    return render_template("login.html")


def get_user_by_name(name):
    return db.get_db().execute(
        """SELECT * FROM users
           WHERE name = ? COLLATE NOCASE AND deactivated_at IS NULL""",
        (name.strip(),),
    ).fetchone()


@app.route("/set-password", methods=["GET", "POST"])
def set_password():
    pending_id = session.get("pending_user_id")
    if pending_id is None:
        return redirect(url_for("login"))
    conn = db.get_db()
    user = conn.execute(
        "SELECT * FROM users WHERE id = ? AND deactivated_at IS NULL",
        (pending_id,),
    ).fetchone()
    if user is None or user["password_hash"] is not None:
        session.clear()
        return redirect(url_for("login"))
    if request.method == "POST":
        pw1 = request.form.get("password", "")
        pw2 = request.form.get("password_again", "")
        if len(pw1) < MIN_PASSWORD_LENGTH:
            flash(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
        elif pw1 != pw2:
            flash("The two passwords don't match. Type them again.")
        else:
            conn.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (generate_password_hash(pw1), user["id"]),
            )
            conn.commit()
            session.clear()
            session["user_id"] = user["id"]
            return redirect(url_for("home"))
    return render_template("set_password.html", user=user)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


def menu_for(user):
    user_roles = set(auth.roles_for(user["id"]))
    return [s for s in SECTIONS if s["endpoint"] and user_roles & s["roles"]]


@app.context_processor
def inject_menu():
    """The menu bar in base.html: live sections for the signed-in user."""
    if not session.get("user_id"):
        return {"menu": []}
    user = auth.current_user()
    if user is None:
        return {"menu": []}
    return {"menu": menu_for(user)}


@app.route("/")
@auth.login_required
def home():
    user = auth.current_user()
    user_roles = set(auth.roles_for(user["id"]))
    return render_template("home.html", user=user,
                           user_roles=sorted(user_roles),
                           tasks=todos.task_list(user, user_roles),
                           recently_done=todos.recently_done(),
                           priorities=todos.PRIORITIES,
                           users=todos.active_users(),
                           todo_ready=todos._has_table("todo"))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001, debug=False)
