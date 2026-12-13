"""Event writes and per-booking reconciliation.

Every stored event becomes a ``message`` row (direction IN, channel
'email') carrying its raw source. Booking state is never written from one
event: after a run, each confirmation code the run touched is reconciled
from ALL its stored events, re-parsed from raw_source and ordered by
occurred_at, so the result is the same in any delivery order and on any
re-import.
"""
from __future__ import annotations

import dataclasses
import json
import sqlite3

from . import airbnb
from .sources import ReservationEvent

_KIND_ORDER = {"confirmed": 0, "changed": 1, "cancelled": 2}
_DETAIL_KINDS = ("confirmed", "changed")
_DETAIL_FIELDS = ("check_in", "check_out", "party", "guest_paid", "payout",
                  "currency", "listing_name", "guest_name")


def event_from_raw(raw: bytes | None) -> ReservationEvent | None:
    """Rebuild an event from stored raw_source (email bytes or event JSON)."""
    if not raw:
        return None
    raw = bytes(raw)
    if raw.startswith(b"{"):
        try:
            d = json.loads(raw.decode("utf-8"))
            return ReservationEvent(**{k: v for k, v in d.items() if k != "raw"})
        except (ValueError, TypeError):
            pass
    return airbnb.parse_email(raw)


def _raw_for(ev: ReservationEvent) -> bytes:
    if ev.raw is not None:
        return ev.raw
    d = {k: v for k, v in dataclasses.asdict(ev).items() if k != "raw"}
    return json.dumps(d, sort_keys=True).encode("utf-8")


def _cancellation_type_id(conn: sqlite3.Connection) -> int:
    conn.execute("INSERT OR IGNORE INTO t_notifications (notification_type) "
                 "VALUES ('Cancellation')")
    return conn.execute("SELECT id FROM t_notifications "
                        "WHERE notification_type = 'Cancellation'").fetchone()[0]


def store_event(conn: sqlite3.Connection, ev: ReservationEvent) -> int | None:
    """Write one event as a message row; None if its source_msg_id is known.

    The booking links are set later by ``reconcile``; here parse_state is
    'unrecognised' or the provisional 'unresolved'.
    """
    if conn.execute("SELECT 1 FROM message WHERE source_msg_id = ?",
                    (ev.source_msg_id,)).fetchone():
        return None
    text = ev.text or ""
    if ev.confirmation_code and ev.confirmation_code not in text:
        text += f" [{ev.confirmation_code}]"
    state = "unrecognised" if ev.kind == "unrecognised" else "unresolved"
    notif = _cancellation_type_id(conn) if ev.kind == "cancelled" else None
    cur = conn.execute(
        "INSERT INTO message (date, direction, orig_txt, t_notification_id, "
        "source_msg_id, channel, raw_source, parse_state) "
        "VALUES (?, 'IN', ?, ?, ?, 'email', ?, ?)",
        (ev.occurred_at, text, notif, ev.source_msg_id, _raw_for(ev), state))
    conn.commit()
    return cur.lastrowid


def unresolved_codes(conn: sqlite3.Connection) -> set[str]:
    """Confirmation codes of stored messages still 'unresolved'."""
    out: set[str] = set()
    for (raw,) in conn.execute("SELECT raw_source FROM message "
                               "WHERE parse_state = 'unresolved'").fetchall():
        ev = event_from_raw(raw)
        if ev and ev.kind != "unrecognised" and ev.confirmation_code:
            out.add(ev.confirmation_code)
    return out


def reconcile(conn: sqlite3.Connection, codes: set[str]) -> None:
    """Recompute booking state and message links for each code."""
    for code in sorted(codes):
        _reconcile_code(conn, code)
    conn.commit()


def _reconcile_code(conn: sqlite3.Connection, code: str) -> None:
    rows = conn.execute(
        "SELECT id, raw_source FROM message WHERE orig_txt LIKE ? "
        "OR booking_id IN (SELECT id FROM bookings WHERE confirmation_code = ?)",
        ("%" + code + "%", code)).fetchall()
    evs: list[tuple[ReservationEvent, int]] = []
    for mid, raw in rows:
        ev = event_from_raw(raw)
        if ev and ev.kind != "unrecognised" and ev.confirmation_code == code:
            evs.append((ev, mid))
    evs.sort(key=lambda t: (t[0].occurred_at, _KIND_ORDER.get(t[0].kind, 3),
                            t[0].source_msg_id))
    details = [e for e, _ in evs if e.kind in _DETAIL_KINDS]
    statuses = [e for e, _ in evs if e.kind in ("confirmed", "cancelled")]

    row = conn.execute(
        "SELECT id, guest_id, status, state_at, source, booking_date, state_baseline "
        "FROM bookings "
        "WHERE confirmation_code = ?", (code,)).fetchone()
    booking_id, guest_id = (row[0], row[1]) if row else (None, None)
    src = row[4] if row else "airbnb_email"
    merged: dict = {}
    for e in details:
        for f in _DETAIL_FIELDS:
            if getattr(e, f) is not None:
                merged[f] = getattr(e, f)
    state_at = max([e.occurred_at for e in (details[-1:] + statuses[-1:])] or [None],
                   key=lambda v: v or "")

    # When bookings.state_baseline = 1 the booking's stored (status, state_at)
    # is a baseline event (a migrated legacy cancellation). It is overridden
    # only by a status event strictly newer than state_at; the flag is then
    # cleared and later imports see ordinary events only.
    base_at = row[3] if row else None
    baseline = bool(row and row[6] and base_at)
    status = None
    if statuses:
        status = "cancelled" if statuses[-1].kind == "cancelled" else "confirmed"
    clear_baseline = False
    if baseline:
        if statuses and statuses[-1].occurred_at > base_at:
            clear_baseline = True
        else:
            status, state_at = None, base_at  # the baseline stands

    if details:
        unit = None
        if merged.get("listing_name"):
            unit = conn.execute(
                "SELECT id, name FROM unit WHERE airbnb_listing_name = ?",
                (merged["listing_name"],)).fetchone()
        cur_id = None
        if merged.get("currency"):
            r = conn.execute("SELECT id FROM currency WHERE code = ?",
                             (merged["currency"],)).fetchone()
            cur_id = r[0] if r else None
        cols = {"check_in": merged.get("check_in"), "check_out": merged.get("check_out"),
                "num_coming": merged.get("party"), "guest_paid": merged.get("guest_paid"),
                "host_payout": merged.get("payout"), "currency_id": cur_id,
                "unit_id": unit[0] if unit else None,
                "suite": unit[1] if unit else None}
        # booking_date: the earliest confirmation (else earliest detail event).
        first = ([e for e in details if e.kind == "confirmed"] or details)[0]
        bdate = first.occurred_at[:10]
        if booking_id is None:
            cur = conn.execute("INSERT INTO guest (fullname) VALUES (?)",
                               (merged.get("guest_name") or "Unknown guest",))
            guest_id = cur.lastrowid
            cur = conn.execute(
                "INSERT INTO bookings (guest_id, booking_date, confirmation_code, "
                "source, status) VALUES (?, ?, ?, 'airbnb_email', 'confirmed')",
                (guest_id, bdate, code))
            booking_id = cur.lastrowid
        elif src == "airbnb_email" or not row[5]:
            cols["booking_date"] = bdate
        keep = {k: v for k, v in cols.items()
                if v is not None or k in ("unit_id", "suite")}
        if not merged.get("listing_name"):
            keep.pop("unit_id"), keep.pop("suite")
        if keep:
            sets = ", ".join(f"{k} = ?" for k in keep)
            conn.execute(f"UPDATE bookings SET {sets} WHERE id = ?",
                         (*keep.values(), booking_id))
        # The name follows the latest detail event, but never rewrite a guest
        # row that is shared or that a person maintains.
        name = merged.get("guest_name")
        if (name and src == "airbnb_email" and guest_id is not None
                and not conn.execute("SELECT 1 FROM bookings WHERE guest_id = ? "
                                     "AND id != ?", (guest_id, booking_id)).fetchone()):
            conn.execute("UPDATE guest SET fullname = ? WHERE id = ? AND fullname != ?",
                         (name, guest_id, name))
    if booking_id is not None and status:
        conn.execute("UPDATE bookings SET status = ? WHERE id = ?", (status, booking_id))
    if booking_id is not None and state_at:
        conn.execute("UPDATE bookings SET state_at = ? WHERE id = ?",
                     (state_at, booking_id))
    if booking_id is not None and clear_baseline:
        conn.execute("UPDATE bookings SET state_baseline = 0 WHERE id = ?",
                     (booking_id,))

    for _, mid in evs:
        if booking_id is None:
            conn.execute("UPDATE message SET booking_id = NULL, guest_id = NULL, "
                         "parse_state = 'unresolved' WHERE id = ?", (mid,))
        else:
            conn.execute("UPDATE message SET booking_id = ?, guest_id = ?, "
                         "parse_state = 'linked' WHERE id = ?",
                         (booking_id, guest_id, mid))


def link_orphans(conn: sqlite3.Connection) -> None:
    """Link code-less guest messages by name + listing + stay dates.

    Re-evaluated every run, linked messages included: exactly one matching
    booking links; otherwise the message is unresolved with its links
    cleared. Messages carrying a confirmation code are never touched here.
    """
    rows = conn.execute("SELECT id, raw_source FROM message "
                        "WHERE parse_state IN ('unresolved', 'linked')").fetchall()
    for mid, raw in rows:
        ev = event_from_raw(raw)
        if (not ev or ev.kind != "message" or ev.confirmation_code
                or not (ev.guest_name and ev.listing_name and ev.check_in
                        and ev.check_out)):
            continue
        hits = conn.execute(
            "SELECT b.id, b.guest_id FROM bookings b "
            "JOIN guest g ON g.id = b.guest_id JOIN unit u ON u.id = b.unit_id "
            "WHERE lower(g.fullname) = lower(?) AND u.airbnb_listing_name = ? "
            "AND b.check_in = ? AND b.check_out = ?",
            (ev.guest_name, ev.listing_name, ev.check_in, ev.check_out)).fetchall()
        if len(hits) == 1:
            conn.execute("UPDATE message SET booking_id = ?, guest_id = ?, "
                         "parse_state = 'linked' WHERE id = ?",
                         (hits[0][0], hits[0][1], mid))
        else:
            conn.execute("UPDATE message SET booking_id = NULL, guest_id = NULL, "
                         "parse_state = 'unresolved' WHERE id = ?", (mid,))
    conn.commit()


def count_unresolved(conn: sqlite3.Connection, message_ids: list[int],
                     codes: set[str]) -> int:
    """Unresolved messages among message_ids plus touched bookings with no unit."""
    n = 0
    for i in range(0, len(message_ids), 500):
        chunk = message_ids[i:i + 500]
        n += conn.execute(
            f"SELECT COUNT(*) FROM message WHERE parse_state = 'unresolved' "
            f"AND id IN ({','.join('?' * len(chunk))})", chunk).fetchone()[0]
    for code in codes:
        n += conn.execute("SELECT COUNT(*) FROM bookings WHERE confirmation_code = ? "
                          "AND unit_id IS NULL", (code,)).fetchone()[0]
    return n


def reprocess(conn: sqlite3.Connection, only_unrecognised: bool = True) -> dict[str, int]:
    """Re-parse stored raw_source with the current parser and reconcile.

    Returns counts: examined, recognised (was unrecognised, now a known
    kind), still_unrecognised.
    """
    sql = "SELECT id, raw_source, parse_state FROM message WHERE raw_source IS NOT NULL"
    if only_unrecognised:
        sql += " AND parse_state = 'unrecognised'"
    out = {"examined": 0, "recognised": 0, "still_unrecognised": 0}
    codes: set[str] = set()
    cancel_id = None
    for mid, raw, state in conn.execute(sql).fetchall():
        out["examined"] += 1
        ev = event_from_raw(raw)
        if ev is None or ev.kind == "unrecognised":
            out["still_unrecognised"] += 1
            continue
        if state == "unrecognised":
            out["recognised"] += 1
            conn.execute("UPDATE message SET parse_state = 'unresolved' WHERE id = ?",
                         (mid,))
        if ev.kind == "cancelled":
            cancel_id = cancel_id or _cancellation_type_id(conn)
            conn.execute("UPDATE message SET t_notification_id = ? WHERE id = ?",
                         (cancel_id, mid))
        if ev.confirmation_code:
            codes.add(ev.confirmation_code)
    reconcile(conn, codes)
    link_orphans(conn)
    return out
