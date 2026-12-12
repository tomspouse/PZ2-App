"""Login state and role checks, shared by all parts of the app."""

from functools import wraps

from flask import abort, redirect, session, url_for

from db import get_db


def current_user():
    """The logged-in users row, or None."""
    user_id = session.get("user_id")
    if user_id is None:
        return None
    return get_db().execute(
        "SELECT * FROM users WHERE id = ? AND deactivated_at IS NULL",
        (user_id,),
    ).fetchone()


def roles_for(user_id):
    """The user's role names, e.g. ['Director']."""
    rows = get_db().execute(
        """SELECT r.description
           FROM link_user_role l
           JOIN role r ON r.id = l.role_id
           WHERE l.user_id = ? AND r.deactivated_at IS NULL
           ORDER BY r.description""",
        (user_id,),
    ).fetchall()
    return [row["description"] for row in rows]


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if current_user() is None:
            session.clear()
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped


def roles_required(*allowed):
    """Allow only users holding at least one of the named roles."""

    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = current_user()
            if user is None:
                session.clear()
                return redirect(url_for("login"))
            if not set(roles_for(user["id"])) & set(allowed):
                abort(403)
            return view(*args, **kwargs)

        return wrapped

    return decorator
