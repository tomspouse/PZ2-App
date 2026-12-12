"""Request security shared by the whole app: CSRF tokens on every
state-changing request, and a login-attempt throttle."""

import hmac
import secrets
import threading
import time
from collections import OrderedDict

from flask import abort, request, session

CSRF_FIELD = "csrf_token"
CSRF_HEADER = "X-CSRF-Token"
_SAFE_METHODS = {"GET", "HEAD", "OPTIONS", "TRACE"}

THROTTLE_MAX_FAILURES = 5
THROTTLE_WINDOW_SECONDS = 15 * 60


def csrf_token() -> str:
    """The session's CSRF token, created on first use."""
    token = session.get("_csrf")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf"] = token
    return token


def _check_csrf() -> None:
    if request.method in _SAFE_METHODS:
        return
    expected = session.get("_csrf")
    sent = request.form.get(CSRF_FIELD) or request.headers.get(CSRF_HEADER) or ""
    if not expected or not hmac.compare_digest(expected, sent):
        abort(400, description="The form expired or did not come from this app. "
                               "Go back, reload the page and try again.")


def init_app(app) -> None:
    """Install the CSRF check and expose csrf_token() to templates."""
    app.before_request(_check_csrf)
    app.jinja_env.globals["csrf_token"] = csrf_token


def normalise_login_name(name: str) -> str:
    """The name exactly as the users lookup matches it (stripped,
    case-insensitive), so throttle keys and accounts line up."""
    return name.strip().casefold()


class LoginThrottle:
    """In-process failed-login counter keyed by (name, remote address).

    Five failures inside the window lock that key until the window passes.
    State lives in this process only, which suits the single-process app.
    """

    def __init__(self, max_failures: int = THROTTLE_MAX_FAILURES,
                 window: int = THROTTLE_WINDOW_SECONDS, clock=time.monotonic):
        self.max_failures = max_failures
        self.window = window
        self.clock = clock
        # Ordered by each key's latest failure, so expired keys - including
        # names never tried again - are dropped from the front.
        self._failures: OrderedDict[tuple[str, str], list[float]] = OrderedDict()
        self._lock = threading.Lock()

    def _key(self, name: str, addr: str | None) -> tuple[str, str]:
        return normalise_login_name(name), addr or ""

    def _recent(self, key: tuple[str, str]) -> list[float]:
        cutoff = self.clock() - self.window
        while self._failures:
            oldest = next(iter(self._failures))
            if self._failures[oldest][-1] > cutoff:
                break
            self._failures.pop(oldest)
        recent = [t for t in self._failures.get(key, []) if t > cutoff]
        if recent:
            self._failures[key] = recent
        else:
            self._failures.pop(key, None)
        return recent

    def is_locked(self, name: str, addr: str | None) -> bool:
        with self._lock:
            return len(self._recent(self._key(name, addr))) >= self.max_failures

    def record_failure(self, name: str, addr: str | None) -> None:
        with self._lock:
            key = self._key(name, addr)
            self._failures[key] = self._recent(key) + [self.clock()]
            self._failures.move_to_end(key)

    def __len__(self) -> int:
        with self._lock:
            return len(self._failures)

    def clear(self, name: str, addr: str | None) -> None:
        with self._lock:
            self._failures.pop(self._key(name, addr), None)

    def reset(self) -> None:
        with self._lock:
            self._failures.clear()


login_throttle = LoginThrottle()
