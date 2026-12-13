"""House clock: the business runs on Kenya time wherever the server runs.
Offline; no database needed beyond an in-memory one."""
import os
import sqlite3
from datetime import datetime, timezone

os.environ.pop("PZ2_TZ", None)
import clock  # noqa: E402

passed = 0


def check(label, cond):
    global passed
    assert cond, f"FAILED: {label}"
    passed += 1


# 22:30 UTC on 12 Dec is 01:30 on 13 Dec in Kenya (UTC+3, no DST).
late = datetime(2026, 12, 12, 22, 30, tzinfo=timezone.utc)
check("house zone defaults to Kenya, UTC+3",
      clock.HOUSE_TZ.utcoffset(late).total_seconds() == 3 * 3600)
check("house_now converts a UTC instant to Kenya time",
      clock.house_now(late).strftime("%Y-%m-%d %H:%M") == "2026-12-13 01:30")
check("house_today is Kenya's date, not the server's",
      clock.house_today(late) == "2026-12-13")
check("a stored naive UTC timestamp shows in house time",
      clock.to_house("2026-12-12 22:30:00") == "2026-12-13 01:30")
check("blank or unreadable timestamps show blank",
      clock.to_house(None) == "" and clock.to_house("not a time") == "")
check("label names the zone", clock.LABEL == "EAT")

conn = sqlite3.connect(":memory:")
clock.register(conn)
got = conn.execute("SELECT house_today()").fetchone()[0]
check("SQL house_today() matches Python", got == clock.house_today())

print(f"OK {passed} clock checks")
