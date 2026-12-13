"""Reservation events and the sources that yield them.

The store consumes only ``ReservationEvent`` objects. Email sources parse
each message with ``ingest.airbnb``; a channel manager later becomes a
source that yields events straight from its API (``FakeEventSource`` proves
that path with no email involved).
"""
from __future__ import annotations

import imaplib
import os
from dataclasses import dataclass
from typing import Iterable, Iterator, Protocol

EPOCH = "1970-01-01 00:00:00"
KINDS = ("confirmed", "cancelled", "changed", "message", "payout", "unrecognised")


@dataclass
class ReservationEvent:
    """One thing that happened to a reservation, from any source.

    Dates are ISO (YYYY-MM-DD); ``occurred_at`` is UTC 'YYYY-MM-DD HH:MM:SS'
    (the email's Date header), which is what reconciliation orders by.
    ``raw`` is the original email bytes, or None for non-email events.
    """

    kind: str
    confirmation_code: str | None = None
    guest_name: str | None = None
    listing_name: str | None = None
    check_in: str | None = None
    check_out: str | None = None
    party: int | None = None
    guest_paid: int | None = None
    payout: int | None = None
    currency: str | None = None
    occurred_at: str = EPOCH
    source_msg_id: str = ""
    text: str = ""
    raw: bytes | None = None


class EventSource(Protocol):
    """Anything that yields reservation events.

    ``name`` is recorded on the ingest_run row. An email source may also
    carry an int ``skipped`` (mails not from Airbnb or not authenticated), read after ``events``.
    """

    name: str

    def events(self) -> Iterable[ReservationEvent]:
        """Yield the events currently available."""
        ...


class _EmailSource:
    """Base for sources of raw email bytes; parses them through airbnb.py."""

    name = "email"

    def __init__(self, require_auth: bool = False) -> None:
        self.skipped = 0
        self.require_auth = require_auth

    def _raws(self) -> Iterator[bytes]:
        raise NotImplementedError

    def events(self) -> Iterator[ReservationEvent]:
        """Parse each raw message.

        Non-Airbnb mail, and (when ``require_auth``) mail whose topmost
        Authentication-Results lacks an airbnb.com dkim=pass, is counted in
        ``skipped`` and not yielded.
        """
        from . import airbnb

        self.skipped = 0
        for raw in self._raws():
            ev = airbnb.parse_email(raw)
            if ev is None or (self.require_auth and not airbnb.authenticated(raw)):
                self.skipped += 1
            else:
                yield ev


class MailboxSource(_EmailSource):
    """Gmail (or any IMAP) mailbox, read-only.

    Selects the folder READONLY and fetches with BODY.PEEK[], so no flag is
    changed; it never deletes or moves mail. Within one process it
    remembers the UIDs already read, so a long-running watcher does not
    re-download the whole folder each poll (the store de-duplicates anyway).
    Mail must carry the receiving server's airbnb.com dkim=pass.
    """

    def __init__(self, host: str, user: str, password: str,
                 folder: str = "INBOX", timeout: float = 60.0) -> None:
        super().__init__(require_auth=True)
        self.host, self.user, self.password = host, user, password
        self.folder, self.timeout = folder, timeout
        self.name = f"imap:{host}/{folder}"
        self._seen: set[bytes] = set()
        self._validity: bytes | None = None

    def _raws(self) -> Iterator[bytes]:
        conn = imaplib.IMAP4_SSL(self.host, timeout=self.timeout)
        try:
            conn.login(self.user, self.password)
            typ, _ = conn.select(f'"{self.folder}"', readonly=True)
            if typ != "OK":
                raise imaplib.IMAP4.error(f"cannot open folder {self.folder}")
            validity = (conn.response("UIDVALIDITY")[1] or [None])[0]
            if validity != self._validity:
                self._seen.clear()
                self._validity = validity
            typ, data = conn.uid("SEARCH", "FROM", '"airbnb.com"')
            if typ != "OK":
                raise imaplib.IMAP4.error("search failed")
            for uid in (data[0] or b"").split():
                if uid in self._seen:
                    continue
                typ, parts = conn.uid("FETCH", uid, "(BODY.PEEK[])")
                if (typ != "OK" or not parts or not isinstance(parts[0], tuple)
                        or not isinstance(parts[0][1], bytes)):
                    raise imaplib.IMAP4.error(f"cannot fetch UID {uid!r}")
                yield parts[0][1]
                self._seen.add(uid)  # only after the caller has consumed it
        finally:
            try:
                conn.logout()
            except Exception:
                pass


class EmlDirSource(_EmailSource):
    """A folder of .eml files, read in file-name order.

    The folder is operator-supplied (a historic export, calibration), so
    sender authentication is not required unless ``require_auth`` is set.
    """

    def __init__(self, path: str, require_auth: bool = False) -> None:
        super().__init__(require_auth=require_auth)
        self.path = path
        self.name = f"eml:{os.path.basename(os.path.normpath(path))}"

    def _raws(self) -> Iterator[bytes]:
        for fn in sorted(os.listdir(self.path)):
            if fn.lower().endswith(".eml"):
                with open(os.path.join(self.path, fn), "rb") as f:
                    yield f.read()


class FakeMailbox(_EmailSource):
    """In-memory mailbox of raw messages; same parsing path as MailboxSource.

    ``messages`` may be appended to between runs. ``error`` is raised when
    ``events`` starts, or after ``fail_after`` messages if that is given.
    """

    name = "fake-mailbox"

    def __init__(self, messages: list[bytes] | None = None,
                 error: Exception | None = None,
                 fail_after: int | None = None, require_auth: bool = True) -> None:
        super().__init__(require_auth=require_auth)
        self.messages = messages if messages is not None else []
        self.error, self.fail_after = error, fail_after

    def _raws(self) -> Iterator[bytes]:
        if self.error is not None and self.fail_after is None:
            raise self.error
        for i, raw in enumerate(list(self.messages)):
            if self.error is not None and i == self.fail_after:
                raise self.error
            yield raw


class FakeEventSource:
    """Non-email events (the channel-manager path); ``raw`` stays None."""

    name = "fake-events"

    def __init__(self, events: list[ReservationEvent]) -> None:
        self._events = events

    def events(self) -> Iterator[ReservationEvent]:
        """Yield the events given at construction."""
        yield from self._events
