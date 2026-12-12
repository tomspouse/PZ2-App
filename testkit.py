"""Shared helpers for the PZ2 test suites.

Import this BEFORE importing the app: it switches live exchange-rate
fetching off so no test ever reaches the internet.
"""

import os
import secrets
import sqlite3

from flask.testing import FlaskClient
from werkzeug.security import generate_password_hash

os.environ["PZ2_FX_LIVE"] = "0"

TEST_PASSWORD = "testing-123"
_SAFE = {"GET", "HEAD", "OPTIONS", "TRACE"}


class CsrfClient(FlaskClient):
    """A test client that sends the session's CSRF token with every
    state-changing request, like a browser filling in the hidden field.
    Pass csrf=False to send a request without it, or csrf="<value>" to
    send a specific (wrong) token."""

    def _token(self) -> str:
        with self.session_transaction() as sess:
            token = sess.get("_csrf")
            if not token:
                token = secrets.token_urlsafe(32)
                sess["_csrf"] = token
        return token

    def open(self, *args, **kwargs):
        csrf = kwargs.pop("csrf", True)
        method = (kwargs.get("method") or "GET").upper()
        if method not in _SAFE and csrf is not False:
            token = self._token() if csrf is True else csrf
            data = kwargs.get("data")
            data = {} if data is None else data
            if isinstance(data, dict):
                data = dict(data)
                data.setdefault("csrf_token", token)
                kwargs["data"] = data
        return super().open(*args, **kwargs)


def install(app) -> None:
    """Make app.test_client() return CsrfClient and clear login throttling."""
    import security
    app.test_client_class = CsrfClient
    security.login_throttle.reset()


def give_password(db_path: str, name: str, password: str = TEST_PASSWORD) -> None:
    """Set a password for a user who has none, as the Sysadmin would with
    manage.py set-password."""
    conn = sqlite3.connect(db_path)
    conn.execute("UPDATE users SET password_hash = ? "
                 "WHERE name = ? COLLATE NOCASE AND password_hash IS NULL",
                 (generate_password_hash(password), name))
    conn.commit()
    conn.close()


def login(client, name: str, password: str = TEST_PASSWORD):
    """Sign in, giving the user a password first if they have none."""
    give_password(os.environ["PZ2_DB"], name, password)
    return client.post("/login", data={"name": name, "password": password},
                       follow_redirects=True)
