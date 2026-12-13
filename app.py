"""
PZ2 IMS — Phase 2: everything from stage 1 (login, first-login password,
role-aware Home Screen) plus the Guest and Price-List entry, edit and
search screens.

Start with:   python3 app.py     then browse to http://localhost:5001
"""

import os
import secrets
from datetime import timedelta

from flask import (
    Flask, flash, redirect, render_template, request, session, url_for
)
from werkzeug.security import check_password_hash, generate_password_hash

import auth
import board
import db
import security
import dbbrowser
import guests
import invoices
import mail_import
import pricelist
import todos

APP_DIR = os.path.dirname(os.path.abspath(__file__))
INSTANCE_DIR = os.path.join(APP_DIR, "instance")
SECRET_FILE = os.path.join(INSTANCE_DIR, "secret_key")

MIN_PASSWORD_LENGTH = 8
WALLBOARD_SESSION = timedelta(days=90)


def _load_secret_key():
    """PZ2_SECRET_KEY from the environment (servers), else a key file
    created once under instance/ (local runs)."""
    from_env = os.environ.get("PZ2_SECRET_KEY", "").strip()
    if from_env:
        return from_env
    os.makedirs(INSTANCE_DIR, exist_ok=True)
    if not os.path.exists(SECRET_FILE):
        with open(SECRET_FILE, "w") as f:
            f.write(secrets.token_hex(32))
        os.chmod(SECRET_FILE, 0o600)
    with open(SECRET_FILE) as f:
        return f.read().strip()


app = Flask(__name__)
app.secret_key = _load_secret_key()
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("PZ2_SECURE_COOKIES") == "1",
    # Only sessions marked permanent use this: the kitchen kiosk's (below).
    PERMANENT_SESSION_LIFETIME=WALLBOARD_SESSION,
)
security.init_app(app)
db.init_app(app)
app.register_blueprint(guests.bp)
app.register_blueprint(pricelist.bp)
app.register_blueprint(invoices.bp)
app.register_blueprint(dbbrowser.bp)
app.register_blueprint(todos.bp)
app.register_blueprint(board.bp)
app.register_blueprint(mail_import.bp)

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
        "title": "Mail import",
        "menu": "Mail import",
        "blurb": "Airbnb emails read from the mailbox, and what could not be filed.",
        "roles": {"Director", "Sysadmin"},
        "endpoint": "mail_import.status",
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


NOT_RECOGNISED = "Name or password not recognised. Check them and try again."


@app.route("/login", methods=["GET", "POST"])
def login():
    if auth.current_user() is not None:
        return redirect(url_for("home"))
    if request.method == "POST":
        name = request.form.get("name", "")
        password = request.form.get("password", "")
        addr = request.remote_addr
        if security.login_throttle.is_locked(name, addr):
            flash("Too many failed attempts. Wait 15 minutes and try again.")
            return render_template("login.html"), 429
        user = get_user_by_name(name)
        if (user is not None and user["password_hash"] is not None
                and check_password_hash(user["password_hash"], password)):
            security.login_throttle.clear(name, addr)
            session.clear()
            session["user_id"] = user["id"]
            if set(auth.roles_for(user["id"])) == {"Wallboard"}:
                # The kitchen screen signs in once and stays signed in.
                session.permanent = True
                return redirect(url_for("board.show"))
            return redirect(url_for("home"))
        else:
            security.login_throttle.record_failure(name, addr)
            flash(NOT_RECOGNISED)
    return render_template("login.html")


def get_user_by_name(name):
    return db.get_db().execute(
        """SELECT * FROM users
           WHERE name = ? COLLATE NOCASE AND deactivated_at IS NULL""",
        (name.strip(),),
    ).fetchone()


@app.route("/set-password", methods=["GET", "POST"])
@auth.login_required
def set_password():
    """A signed-in user changes their own password. First passwords are set
    by the Sysadmin with `python3 manage.py set-password <name>`."""
    user = auth.current_user()
    if request.method == "POST":
        current = request.form.get("current_password", "")
        pw1 = request.form.get("password", "")
        pw2 = request.form.get("password_again", "")
        if not check_password_hash(user["password_hash"], current):
            flash("Your current password is not right.")
        elif len(pw1) < MIN_PASSWORD_LENGTH:
            flash(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
        elif pw1 != pw2:
            flash("The two passwords don't match. Type them again.")
        else:
            conn = db.get_db()
            conn.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (generate_password_hash(pw1), user["id"]),
            )
            conn.commit()
            flash("Password changed.")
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


# Screens a user holding only the Wallboard role may reach: the kitchen
# kiosk sees the board and nothing else.
KIOSK_ENDPOINTS = {"board.show", "login", "logout", "static"}


@app.before_request
def fence_kiosk():
    """Send a Wallboard-only user to the board from every other screen."""
    if request.endpoint in KIOSK_ENDPOINTS or "user_id" not in session:
        return None
    if set(auth.roles_for(session["user_id"])) == {"Wallboard"}:
        return redirect(url_for("board.show"))
    return None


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
    app.run(host=os.environ.get("PZ2_HOST", "127.0.0.1"),
            port=int(os.environ.get("PZ2_PORT", "5001")), debug=False)
