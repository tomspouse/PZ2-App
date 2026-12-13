"""Kitchen wallboard (/board), mail-import page and the guest Messages
window. Offline: a tmp DB built from schema_for_tests.sql plus the
numbered migrations; ingest is stubbed."""
import os
import sqlite3
import sys
import tempfile
import types
from datetime import date, datetime, timedelta, timezone

tmpdir = tempfile.mkdtemp()
db_path = os.path.join(tmpdir, "test.sqlite3")
os.environ["PZ2_DB"] = db_path

import migrate  # noqa: E402

conn = sqlite3.connect(db_path)
conn.execute("PRAGMA foreign_keys = ON")
conn.executescript(open("schema_for_tests.sql").read())
conn.executemany("INSERT INTO users (id, name, fullname) VALUES (?, ?, ?)",
                 [(1, "Dir", "Dir"), (2, "Kiosk", "Kiosk"), (3, "Clerk", "Clerk"),
                  (4, "Sys", "Sys"), (5, "Both", "Both")])
conn.executemany("INSERT INTO role (id, description) VALUES (?, ?)",
                 [(1, "Sysadmin"), (2, "Director"), (3, "Invoice Clerk")])
migrate.apply(conn)  # adds RMS tables, rooms, and the Wallboard role
wb = conn.execute("SELECT id FROM role WHERE description='Wallboard'").fetchone()[0]
conn.executemany("INSERT INTO link_user_role (user_id, role_id) VALUES (?, ?)",
                 [(1, 2), (2, wb), (3, 3), (4, 1), (5, wb), (5, 3)])

for n in ("Alpha", "Beta", "Gamma", "Delta"):
    conn.execute("INSERT INTO room (name) VALUES (?)", (n,))
conn.execute("INSERT INTO room (name, is_active) VALUES ('Retired', 0)")
for n, rooms in [("Alpha", ["Alpha"]), ("Beta", ["Beta"]), ("Gamma", ["Gamma"]),
                 ("Delta", ["Delta"]),
                 ("Alpha+Beta", ["Alpha", "Beta"])]:
    cur = conn.execute("INSERT INTO unit (name, airbnb_listing_name) VALUES (?, ?)",
                       (n, f"Listing {n}"))
    for r in rooms:
        conn.execute("INSERT INTO unit_room (unit_id, room_id) "
                     "SELECT ?, id FROM room WHERE name = ?", (cur.lastrowid, r))
for name in ("Ann Arrival", "Dan Departing", "Pat Pair", "Cy Cancelled",
             "Una Unassigned", "Nina Next", "Ivy Inhouse"):
    conn.execute("INSERT INTO guest (fullname) VALUES (?)", (name,))

import clock  # noqa: E402
today = date.fromisoformat(clock.house_today())  # the board runs on house time


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)



def d(offset):
    return (today + timedelta(days=offset)).isoformat()


def unit(name):
    return conn.execute("SELECT id FROM unit WHERE name=?", (name,)).fetchone()[0]


def guest(name):
    return conn.execute("SELECT id FROM guest WHERE fullname=?", (name,)).fetchone()[0]


def booking(code, who, cin, cout, unit_name, status="confirmed", paid=777):
    conn.execute(
        "INSERT INTO bookings (guest_id, check_in, check_out, confirmation_code, "
        "unit_id, status, guest_paid) VALUES (?,?,?,?,?,?,?)",
        (guest(who), d(cin), d(cout), code, unit(unit_name) if unit_name else None,
         status, paid))


booking("HMARR", "Ann Arrival", 0, 3, "Delta")           # arrives today
booking("HMDEP", "Dan Departing", -3, 0, "Gamma")        # leaves today
booking("HMIN", "Ivy Inhouse", -1, 2, "Gamma")           # in house
booking("HMPAIR", "Pat Pair", -1, 2, "Alpha+Beta")       # pair: both rooms
booking("HMCXL", "Cy Cancelled", -1, 2, "Beta", status="cancelled")
booking("HMUNA", "Una Unassigned", 2, 4, None)
booking("HMNEXT", "Nina Next", 4, 6, "Gamma")
conn.commit()
conn.close()

import testkit  # noqa: E402
from app import app  # noqa: E402
testkit.install(app)


def signin(client, name):
    """Sign in without following the redirect to the Home Screen, whose
    task list needs the full invoice schema this minimal DB lacks."""
    testkit.give_password(db_path, name)
    client.post("/login", data={"name": name, "password": testkit.TEST_PASSWORD})

passed = 0


def check(label, cond):
    global passed
    assert cond, f"FAILED: {label}"
    passed += 1
    print(f"  ok - {label}")


def run(sql, *args):
    c = sqlite3.connect(db_path)
    c.execute(sql, args)
    c.commit()
    c.close()


def page(client, url="/board"):
    r = client.get(url)
    return r, r.get_data(as_text=True)


print("/board access:")
anon = app.test_client()
r = anon.get("/board")
check("not signed in -> redirect to login",
      r.status_code == 302 and "/login" in r.headers["Location"])
clerk = app.test_client()
signin(clerk, "Clerk")
check("signed in without the roles -> 403", clerk.get("/board").status_code == 403)
kiosk = app.test_client()
signin(kiosk, "Kiosk")
r, html = page(kiosk)
check("Wallboard user -> 200", r.status_code == 200)
director = app.test_client()
signin(director, "Dir")
check("Director -> 200", director.get("/board").status_code == 200)
sysadm = app.test_client()
signin(sysadm, "Sys")
check("Sysadmin -> 200", sysadm.get("/board").status_code == 200)

print("Wallboard-only user is fenced in:")
for url in ("/guests/", "/pricelist/", "/db/", "/mail-import", "/invoices/new",
            "/invoices/approvals"):
    r = kiosk.get(url)
    check(f"kiosk cannot open {url}",
          r.status_code in (403, 404) or r.headers.get("Location", "").endswith("/board"))
r = kiosk.post("/mail-import/fetch")
check("kiosk cannot Fetch now",
      r.status_code in (400, 403) or r.headers.get("Location", "").endswith("/board"))
r = kiosk.get("/")
check("kiosk sent from Home Screen to the board",
      r.status_code == 302 and r.headers["Location"].endswith("/board"))
r = kiosk.post("/todo/1/done")
check("kiosk cannot complete a to-do",
      r.status_code in (400, 403) or r.headers.get("Location", "").endswith("/board"))

print("/board content:")
check("refreshes every 60 seconds",
      'http-equiv="refresh" content="60"' in html)
check("shows today's date", today.isoformat() in html)
check("shows every active room", all(n in html for n in ("Alpha", "Beta", "Gamma", "Delta")))
check("inactive room not shown", "Retired" not in html)
check("arrival listed", "Ann Arrival" in html)
check("departure listed", "Dan Departing" in html)
check("in-house guest on a single-room unit", "Ivy Inhouse" in html)
check("pair booking appears on both of its rooms", html.count("Pat Pair") >= 2)
check("cancelled booking never appears", "Cy Cancelled" not in html)
check("unassigned booking in its panel", "Una Unassigned" in html)
check("next-7-days arrivals listed", "Nina Next" in html)
check("no money amounts", "777" not in html)
check("no app menu or controls", "menubar" not in html and "<form" not in html)

print("Room occupancy detail:")
import board  # noqa: E402
with app.app_context():
    rooms = board.room_status(today.isoformat())
by = {r["name"]: r for r in rooms}
check("Alpha holds the pair guest",
      [g["fullname"] for g in by["Alpha"]["guests"]] == ["Pat Pair"])
check("Beta holds the pair guest", [g["fullname"] for g in by["Beta"]["guests"]] == ["Pat Pair"])
check("Gamma holds the in-house guest, not the departing one",
      [g["fullname"] for g in by["Gamma"]["guests"]] == ["Ivy Inhouse"])

print("Stale warning:")
check("no ingest run at all -> warning", "Mail not checked" in html)
fresh = utcnow().strftime("%Y-%m-%d %H:%M:%S")
run("INSERT INTO ingest_run (started_at, finished_at) VALUES (?, ?)", fresh, fresh)
r, html = page(kiosk)
check("recent clean run -> no warning", "Mail not checked" not in html)
run("DELETE FROM ingest_run")
old = (utcnow() - timedelta(minutes=45)).strftime("%Y-%m-%dT%H:%M:%S")
run("INSERT INTO ingest_run (started_at, finished_at) VALUES (?, ?)", old, old)
r, html = page(kiosk)
check("only an old run -> warning names the time",
      "Mail not checked since" in html and "Mail not checked yet" not in html)
run("DELETE FROM ingest_run")
run("INSERT INTO ingest_run (started_at, finished_at, error) VALUES (?, ?, 'boom')",
    fresh, fresh)
r, html = page(kiosk)
check("recent run that errored -> warning", "Mail not checked" in html)
run("DELETE FROM ingest_run")

print("Wallboard session lasts 90 days; others unchanged:")
c = app.test_client()
r = c.post("/login", data={"name": "Kiosk", "password": testkit.TEST_PASSWORD})
check("kiosk login lands on the board", r.status_code == 302 and r.headers["Location"].endswith("/board"))
cookie = r.headers.get("Set-Cookie", "")
check("kiosk cookie has a long expiry", "Expires=" in cookie)
exp = [p for p in cookie.split(";") if "Expires=" in p][0]
from email.utils import parsedate_to_datetime  # noqa: E402
days = (parsedate_to_datetime(exp.split("=", 1)[1].strip()).replace(tzinfo=None)
        - utcnow()).days
check("expiry is about 90 days", 88 <= days <= 90)
c2 = app.test_client()
r = c2.post("/login", data={"name": "Dir", "password": testkit.TEST_PASSWORD})
check("Director session stays a browser-session cookie",
      "Expires=" not in r.headers.get("Set-Cookie", ""))
c3 = app.test_client()
r = c3.post("/login", data={"name": "Both", "password": testkit.TEST_PASSWORD})
check("Wallboard plus another role is not long-lived",
      "Expires=" not in r.headers.get("Set-Cookie", ""))

print("/mail-import:")
check("clerk blocked", clerk.get("/mail-import").status_code == 403)
r = kiosk.get("/mail-import")
check("Wallboard blocked", r.status_code == 403 or r.headers.get("Location", "").endswith("/board"))
run("INSERT INTO ingest_run (started_at, finished_at, source, seen, stored, error) "
    "VALUES ('2026-12-01 10:00:00', '2026-12-01 10:00:05', 'imap', 5, 4, NULL)")
run("INSERT INTO message (guest_id, direction, orig_txt, parse_state, raw_source) "
    "VALUES (NULL, 'IN', 'Weird subject | secret body', 'unrecognised', X'AABB')")
run("INSERT INTO message (guest_id, direction, orig_txt, parse_state) "
    "VALUES (NULL, 'IN', 'Lost message | body', 'unresolved')")
run("INSERT INTO message (guest_id, direction, orig_txt, parse_state) "
    "VALUES (NULL, 'IN', 'Fine one | body', 'linked')")
r, html = page(director, "/mail-import")
check("Director sees the page", r.status_code == 200 and "imap" in html)
check("lists unrecognised subject", "Weird subject" in html)
check("lists unresolved subject", "Lost message" in html)
check("does not list linked messages", "Fine one" not in html)
check("never shows the body", "secret body" not in html)
check("Sysadmin sees it too", sysadm.get("/mail-import").status_code == 200)
check("Director sees the menu entry", 'href="/mail-import"' in director.get("/mail-import").get_data(as_text=True))
check("clerk has no menu entry", 'href="/mail-import"' not in clerk.get("/guests/").get_data(as_text=True))

print("Fetch now:")
fake = types.ModuleType("ingest")
fake.default_source = lambda: None
calls = []


class Result:
    seen, stored, duplicates, unrecognised, skipped, unresolved = 7, 3, 2, 1, 1, 0
    error = None


def fake_run_once(conn, source):
    calls.append(source)
    return Result()


fake.run_once = fake_run_once
sys.modules["ingest"] = fake
r = director.post("/mail-import/fetch", follow_redirects=True)
check("settings unset -> says so", "Mail settings are not configured" in r.get_data(as_text=True)
      and "PZ2_MAIL_USER" in r.get_data(as_text=True))
check("settings unset -> run_once not called", calls == [])
fake.default_source = lambda: "SRC"
r = director.post("/mail-import/fetch", follow_redirects=True)
text = r.get_data(as_text=True)
check("run_once called with the source", calls == ["SRC"])
check("flash carries the counts", "7 seen" in text and "3 stored" in text)
check("fetch needs CSRF", director.post("/mail-import/fetch", csrf=False).status_code == 400)
class Failed(Result):
    error = "login failed"
fake.run_once = lambda conn, source: Failed()
r = director.post("/mail-import/fetch", follow_redirects=True)
check("a failed run shows its error", "login failed" in r.get_data(as_text=True))

print("Guest Messages window:")
gid = sqlite3.connect(db_path).execute(
    "SELECT id FROM guest WHERE fullname='Ann Arrival'").fetchone()[0]
r, html = page(director, f"/guests/{gid}/messages")
check("empty state keeps its wording", "No messages recorded" in html)
run("INSERT INTO message (date, guest_id, direction, orig_txt, channel) "
    "VALUES ('2026-12-01', ?, 'IN', 'Older hello | body one', 'email')", gid)
run("INSERT INTO message (date, guest_id, direction, orig_txt, channel) "
    "VALUES ('2026-12-05', ?, 'OUT', 'Newer reply | body two', 'chat')", gid)
r, html = page(director, f"/guests/{gid}/messages")
check("stored messages shown", "Older hello" in html and "Newer reply" in html)
check("newest first", html.index("Newer reply") < html.index("Older hello"))
check("direction and channel shown", "OUT" in html and "chat" in html)
check("empty-state text gone", "No messages recorded" not in html)

print(f"{passed} checks passed")

# Run times are stored in UTC and shown in local time, as on the board.
import mail_import  # noqa: E402
_utc = "2026-12-13 02:45:55"
_local = datetime(2026, 12, 13, 2, 45, 55, tzinfo=timezone.utc).astimezone(clock.HOUSE_TZ).strftime("%Y-%m-%d %H:%M")
check("Mail-import run time shown in house time", mail_import.local_time(_utc) == _local)
check("Mail-import blank time stays blank", mail_import.local_time(None) == "")
