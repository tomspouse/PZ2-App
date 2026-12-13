"""Mail intake: reservation events from a mailbox (or any source) into the DB.

``run_once`` is the one entry point; ``default_source`` builds the Gmail
mailbox source from the PZ2_MAIL_* environment (None when unset).
"""
from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone

from . import store
from .sources import (EmlDirSource, EventSource, FakeEventSource, FakeMailbox,
                      MailboxSource, ReservationEvent)

__all__ = ["RunResult", "ReservationEvent", "EventSource", "MailboxSource",
           "EmlDirSource", "FakeEventSource", "FakeMailbox", "run_once",
           "default_source"]


@dataclass
class RunResult:
    """Counts for one run; ``error`` is None for a clean run."""

    seen: int = 0
    stored: int = 0
    duplicates: int = 0
    unrecognised: int = 0
    skipped: int = 0
    unresolved: int = 0
    error: str | None = None


def default_source() -> EventSource | None:
    """MailboxSource from PZ2_MAIL_* env, or None if user/password unset."""
    user = os.environ.get("PZ2_MAIL_USER", "")
    password = os.environ.get("PZ2_MAIL_PASSWORD", "")
    if not user or not password:
        return None
    return MailboxSource(os.environ.get("PZ2_MAIL_HOST") or "imap.gmail.com",
                         user, password,
                         os.environ.get("PZ2_MAIL_FOLDER") or "INBOX")


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def run_once(conn: sqlite3.Connection, source: EventSource) -> RunResult:
    """Read the source once, store events, reconcile; record an ingest_run row.

    Source and network errors are recorded in the result, never raised.
    """
    name = getattr(source, "name", type(source).__name__)
    run_id = conn.execute("INSERT INTO ingest_run (started_at, source) VALUES (?, ?)",
                          (_now(), name)).lastrowid
    conn.commit()
    res = RunResult()
    codes: set[str] = set()
    new_ids: list[int] = []
    try:
        for ev in source.events():
            res.seen += 1
            mid = store.store_event(conn, ev)
            if mid is None:
                res.duplicates += 1
                continue
            res.stored += 1
            new_ids.append(mid)
            if ev.kind == "unrecognised":
                res.unrecognised += 1
            elif ev.confirmation_code:
                codes.add(ev.confirmation_code)
    except Exception as e:  # source/network/db failure: record, do not raise
        conn.rollback()
        res.error = f"{type(e).__name__}: {e}"
    res.skipped = int(getattr(source, "skipped", 0) or 0)
    res.seen += res.skipped
    try:
        # Heal earlier failed or interrupted runs: messages still unresolved
        # get their codes reconciled again.
        codes |= store.unresolved_codes(conn)
        store.reconcile(conn, codes)
        store.link_orphans(conn)
        res.unresolved = store.count_unresolved(conn, new_ids, codes)
    except Exception as e:
        conn.rollback()
        res.error = res.error or f"{type(e).__name__}: {e}"
    conn.execute(
        "UPDATE ingest_run SET finished_at = ?, seen = ?, stored = ?, duplicates = ?, "
        "unrecognised = ?, skipped = ?, unresolved = ?, error = ? WHERE id = ?",
        (_now(), res.seen, res.stored, res.duplicates, res.unrecognised,
         res.skipped, res.unresolved, res.error, run_id))
    conn.commit()
    return res
