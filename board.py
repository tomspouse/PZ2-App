"""Kitchen wallboard: one read-only page for the house's screen.

Shows today's arrivals and departures, every active room with its current
guest, bookings with no room assigned, the next week of arrivals, and a
warning when the mail import has not run cleanly lately. Large type, no
controls, no money. Cancelled bookings never appear.
"""

from datetime import date, datetime, timedelta, timezone

from flask import Blueprint, render_template

from auth import roles_required
from db import get_db

bp = Blueprint("board", __name__)

BOARD_ROLES = ("Wallboard", "Director", "Sysadmin")
STALE_AFTER = timedelta(minutes=30)
LOOKAHEAD_DAYS = 7

# Booking columns the board needs, with the unit name the guest booked.
_BOOKING_COLS = """b.id, b.check_in, b.check_out, b.num_coming,
                   g.fullname, u.name AS unit_name"""
_BOOKING_FROM = """FROM bookings b
                   LEFT JOIN guest g ON g.id = b.guest_id
                   LEFT JOIN unit u ON u.id = b.unit_id"""


def arrivals(day: str) -> list:
    """Confirmed bookings checking in on day (ISO date)."""
    return get_db().execute(
        f"SELECT {_BOOKING_COLS} {_BOOKING_FROM} "
        "WHERE b.status = 'confirmed' AND b.check_in = ? ORDER BY g.fullname",
        (day,)).fetchall()


def departures(day: str) -> list:
    """Confirmed bookings checking out on day (ISO date)."""
    return get_db().execute(
        f"SELECT {_BOOKING_COLS} {_BOOKING_FROM} "
        "WHERE b.status = 'confirmed' AND b.check_out = ? ORDER BY g.fullname",
        (day,)).fetchall()


def room_status(day: str) -> list[dict]:
    """Every active room with the guests holding it on day.

    A booking holds a room when its unit covers that room, its status is
    confirmed and check_in <= day < check_out; a pair unit holds both rooms.
    """
    conn = get_db()
    rooms = conn.execute(
        "SELECT id, name FROM room WHERE is_active = 1 ORDER BY name").fetchall()
    held = conn.execute(
        """SELECT ur.room_id, b.id, b.check_in, b.check_out, g.fullname
           FROM bookings b
           JOIN unit_room ur ON ur.unit_id = b.unit_id
           LEFT JOIN guest g ON g.id = b.guest_id
           WHERE b.status = 'confirmed' AND b.check_in <= ? AND b.check_out > ?
           ORDER BY b.check_in, b.id""", (day, day)).fetchall()
    out = []
    for room in rooms:
        guests = [dict(r) for r in held if r["room_id"] == room["id"]]
        out.append({"name": room["name"], "guests": guests})
    return out


def unassigned(day: str, days: int = LOOKAHEAD_DAYS) -> list:
    """Confirmed bookings with no unit, staying or arriving within days."""
    horizon = (date.fromisoformat(day) + timedelta(days=days)).isoformat()
    return get_db().execute(
        f"SELECT {_BOOKING_COLS} {_BOOKING_FROM} "
        "WHERE b.status = 'confirmed' AND b.unit_id IS NULL "
        "AND b.check_in <= ? AND b.check_out > ? ORDER BY b.check_in, b.id",
        (horizon, day)).fetchall()


def upcoming(day: str, days: int = LOOKAHEAD_DAYS) -> list:
    """Confirmed arrivals after day, up to days ahead."""
    horizon = (date.fromisoformat(day) + timedelta(days=days)).isoformat()
    return get_db().execute(
        f"SELECT {_BOOKING_COLS} {_BOOKING_FROM} "
        "WHERE b.status = 'confirmed' AND b.check_in > ? AND b.check_in <= ? "
        "ORDER BY b.check_in, g.fullname", (day, horizon)).fetchall()


def _parse_time(text: str) -> datetime | None:
    """An ingest_run timestamp as an aware UTC datetime; naive values are
    taken as UTC (SQLite's datetime('now')). None if unparseable."""
    try:
        when = datetime.fromisoformat(str(text).strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return when.astimezone(timezone.utc)


def stale_since(now: datetime | None = None) -> str | None:
    """None when a mail-import run finished without error in the last 30
    minutes; otherwise the time of the last clean run (or "never")."""
    now = now or datetime.now(timezone.utc)
    rows = get_db().execute(
        "SELECT finished_at FROM ingest_run "
        "WHERE finished_at IS NOT NULL AND error IS NULL "
        "ORDER BY finished_at DESC LIMIT 20").fetchall()
    times = [t for t in (_parse_time(r["finished_at"]) for r in rows) if t]
    if not times:
        return "never"
    last = max(times)
    if now - last <= STALE_AFTER:
        return None
    return last.astimezone().strftime("%Y-%m-%d %H:%M")


@bp.route("/board")
@roles_required(*BOARD_ROLES)
def show():
    """The wallboard page."""
    now = datetime.now()
    day = now.date().isoformat()
    return render_template(
        "board.html", today=day, weekday=now.strftime("%A"),
        rendered_at=now.strftime("%H:%M"), arrivals=arrivals(day),
        departures=departures(day), rooms=room_status(day),
        unassigned=unassigned(day), upcoming=upcoming(day),
        stale=stale_since())
