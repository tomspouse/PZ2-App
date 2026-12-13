"""The house clock. Times are stored in UTC; the business (today, arrivals,
the kitchen board, the to-do list) runs on the guest house's own time zone,
whatever zone the server is in. PZ2_TZ overrides it (default Africa/Nairobi).
"""

import os
import sqlite3
from datetime import datetime, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DEFAULT_ZONE = "Africa/Nairobi"
# Kenya keeps UTC+3 all year; used only if this machine has no zone database.
_KENYA_FIXED = timezone(timedelta(hours=3), "EAT")


def _house_zone() -> tzinfo:
    """The configured house zone; Kenya's fixed offset if Nairobi's zone
    data is not installed (identical, since Kenya has no daylight saving)."""
    name = os.environ.get("PZ2_TZ", DEFAULT_ZONE)
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        if name == DEFAULT_ZONE:
            return _KENYA_FIXED
        raise


HOUSE_TZ = _house_zone()
LABEL = datetime.now(HOUSE_TZ).tzname() or ""


def house_now(now: datetime | None = None) -> datetime:
    """The current (or given) instant in house time."""
    return (now or datetime.now(timezone.utc)).astimezone(HOUSE_TZ)


def house_today(now: datetime | None = None) -> str:
    """Today's date in house time, as 'YYYY-MM-DD'."""
    return house_now(now).date().isoformat()


def parse_utc(text: str | None) -> datetime | None:
    """A stored timestamp as an aware UTC datetime; naive values are UTC
    (SQLite's datetime('now')). None if blank or unparseable."""
    try:
        when = datetime.fromisoformat(str(text).strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return when.astimezone(timezone.utc)


def to_house(text: str | None, fmt: str = "%Y-%m-%d %H:%M") -> str:
    """A stored UTC timestamp formatted in house time; '' if unreadable."""
    when = parse_utc(text) if text else None
    return when.astimezone(HOUSE_TZ).strftime(fmt) if when else ""


def register(conn: sqlite3.Connection) -> None:
    """Make house_today() callable from SQL on this connection."""
    conn.create_function("house_today", 0, house_today)
