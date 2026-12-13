"""Mail intake: parser shapes, identity, ordering, reprocessing, failures and
the CLI. Offline: synthetic fixtures, in-memory DBs, no IMAP connection."""
import contextlib
import imaplib
import io
import os
import re
import sqlite3

import migrate
from ingest import (EmlDirSource, FakeEventSource, FakeMailbox, MailboxSource, ReservationEvent,
                    airbnb, default_source, run_once, store)
from ingest.__main__ import main
from ingest.airbnb import authenticated

HERE = os.path.dirname(os.path.abspath(__file__))
FX = os.path.join(HERE, "fixtures", "airbnb")
passed = 0


def check(label, cond):
    global passed
    assert cond, f"FAILED: {label}"
    passed += 1
    print(f"  ok - {label}")


def fx(prefix):
    """Raw bytes of the fixture whose name starts with prefix."""
    for fn in sorted(os.listdir(FX)):
        if fn.startswith(prefix):
            return open(os.path.join(FX, fn), "rb").read()
    raise KeyError(prefix)


def fxs(*prefixes):
    return [fx(p) for p in prefixes]


def new_db():
    c = sqlite3.connect(":memory:")
    c.execute("PRAGMA foreign_keys = ON")
    c.executescript(open(os.path.join(HERE, "..", "schema_for_tests.sql")).read())
    migrate.apply(c)
    c.execute("INSERT INTO currency (code) VALUES ('KES')")
    for room, listing in [("Ndovu", "Pumzika-Tu - Ndovu suite"),
                          ("Klipspringer", "Pumzika-Tu - Klipspringer suite"),
                          ("Tembo", "Pumzika-Tu - Tembo family suite")]:
        c.execute("INSERT INTO room (name) VALUES (?)", (room,))
        u = c.execute("INSERT INTO unit (name, airbnb_listing_name) VALUES (?, ?)",
                      (room, listing)).lastrowid
        c.execute("INSERT INTO unit_room (unit_id, room_id) SELECT ?, id FROM room "
                  "WHERE name = ?", (u, room))
    c.commit()
    return c


def ingest(c, raws):
    return run_once(c, FakeMailbox(list(raws)))


def booking(c, code):
    return c.execute(
        "SELECT b.status, b.check_in, b.check_out, b.guest_paid, b.host_payout, "
        "b.num_coming, b.state_at, b.source, g.fullname, b.unit_id, b.guest_id, "
        "b.id, cu.code, b.booking_date FROM bookings b JOIN guest g ON g.id = b.guest_id "
        "LEFT JOIN currency cu ON cu.id = b.currency_id "
        "WHERE b.confirmation_code = ?", (code,)).fetchone()


def n(c, sql, *a):
    return c.execute(sql, a).fetchone()[0]


def snapshot(c):
    """Order-independent picture of the whole DB state."""
    b = c.execute(
        "SELECT b.confirmation_code, b.status, b.check_in, b.check_out, b.guest_paid, "
        "b.host_payout, b.state_at, g.fullname, u.name, b.booking_date FROM bookings b "
        "JOIN guest g ON g.id = b.guest_id LEFT JOIN unit u ON u.id = b.unit_id "
        "ORDER BY b.confirmation_code").fetchall()
    m = c.execute(
        "SELECT m.source_msg_id, m.parse_state, b.confirmation_code FROM message m "
        "LEFT JOIN bookings b ON b.id = m.booking_id ORDER BY m.source_msg_id").fetchall()
    return b, m


AUTH_PASS = ("Authentication-Results: mx.google.com; dkim=pass header.i=@airbnb.com "
             "header.s=s1 header.b=SYNTH; spf=pass smtp.mailfrom=automated@airbnb.com")


def eml(subject, body, date="Mon, 14 Dec 2026 09:00:00 +0300", mid="x1",
        sender="Airbnb <automated@airbnb.com>", auth=AUTH_PASS):
    h = (auth + "\n" if auth else "") + f"From: {sender}\nSubject: {subject}\nDate: {date}\n"
    if mid:
        h += f"Message-ID: <{mid}@fixture.invalid>\n"
    return (h + "\n" + body).encode()


def res_body(code, guest, listing, ci, co):
    return (f"Confirmation code: {code}\nGuest: {guest}\nListing: {listing}\n"
            f"Check-in: {ci}\nCheck-out: {co}\nNumber of guests: 2\n"
            "Total (guest paid): KES 10,000.00\nHost payout: KES 8,500.00\n")


NDOVU = "Pumzika-Tu - Ndovu suite"

print("Confirmation, identity and amounts:")
c = new_db()
r = ingest(c, fxs("01"))
b = booking(c, "HMTEST0001")
check("new code creates booking and guest", b and b[8] == "Amina Test" and n(c, "SELECT COUNT(*) FROM guest") == 1)
check("dates, party, amounts, currency parsed",
      b[1:6] == ("2027-01-10", "2027-01-14", 52000, 44200, 2) and b[12] == "KES")
check("booking source is airbnb_email, status confirmed", b[7] == "airbnb_email" and b[0] == "confirmed")
check("unit linked by listing name", b[9] == n(c, "SELECT id FROM unit WHERE name = 'Ndovu'"))
check("message stored IN/email, linked, raw kept",
      c.execute("SELECT direction, channel, parse_state, booking_id, guest_id, raw_source IS NOT NULL "
                "FROM message").fetchone() == ("IN", "email", "linked", b[11], b[10], 1))
check("result counts", (r.seen, r.stored, r.duplicates, r.unrecognised, r.skipped, r.unresolved, r.error)
      == (1, 1, 0, 0, 0, 0, None))
run = c.execute("SELECT source, seen, stored, error, started_at, finished_at FROM ingest_run").fetchall()
check("one ingest_run row, UTC timestamps, no error",
      len(run) == 1 and run[0][3] is None and run[0][1:3] == (1, 1)
      and re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", run[0][4])
      and re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", run[0][5]))

print("Changes and ordering:")
c = new_db()
ingest(c, fxs("01", "02"))
b = booking(c, "HMTEST0001")
check("later changed dates update the booking",
      b[1:5] == ("2027-01-11", "2027-01-15", 56000, 47600) and b[6] == "2026-12-16 07:00:00")
c = new_db()
ingest(c, fxs("02"))
ingest(c, fxs("01"))
b = booking(c, "HMTEST0001")
check("older confirmation after newer change ignored for state",
      b[1:3] == ("2027-01-11", "2027-01-15") and b[6] == "2026-12-16 07:00:00")
check("...but its message is linked", n(c, "SELECT COUNT(*) FROM message WHERE parse_state='linked'") == 2)

print("Cancellation:")
c = new_db()
ingest(c, fxs("03", "04"))
check("cancellation marks booking cancelled", booking(c, "HMTEST0002")[0] == "cancelled")
check("cancellation message carries the Cancellation notification type",
      n(c, "SELECT COUNT(*) FROM message m JOIN t_notifications t ON t.id = m.t_notification_id "
           "WHERE t.notification_type = 'Cancellation'") == 1)
c = new_db()
r1 = ingest(c, fxs("04"))
check("cancellation before confirmation stored unresolved, no booking",
      booking(c, "HMTEST0002") is None and r1.unresolved == 1
      and n(c, "SELECT parse_state FROM message") == "unresolved")
ingest(c, fxs("03"))
check("applied when the confirmation lands: cancelled, both linked",
      booking(c, "HMTEST0002")[0] == "cancelled"
      and n(c, "SELECT COUNT(*) FROM message WHERE parse_state='linked'") == 2)
c = new_db()
ingest(c, fxs("03", "04", "05"))
check("re-booking after cancellation confirms again", booking(c, "HMTEST0002")[0] == "confirmed")
c = new_db()
ingest(c, fxs("05", "04", "03"))
check("re-booking, delivered reversed, still confirmed", booking(c, "HMTEST0002")[0] == "confirmed")

print("Namesakes and repeat guests:")
c = new_db()
ingest(c, fxs("01", "08"))
check("same name, different codes: two guests, two bookings",
      n(c, "SELECT COUNT(*) FROM guest WHERE fullname = 'Amina Test'") == 2
      and booking(c, "HMTEST0001")[10] != booking(c, "HMTEST0004")[10])
ingest(c, [eml("Reservation confirmed - Amina Test arrives Aug 1",
               res_body("HMTEST0007", "Amina Test", NDOVU, "Aug 1, 2027", "Aug 3, 2027"), mid="rep")])
check("repeat guest, new code: new guest row, no merge",
      n(c, "SELECT COUNT(*) FROM guest WHERE fullname = 'Amina Test'") == 3)

print("Guest messages:")
c = new_db()
ingest(c, fxs("01", "09"))
b = booking(c, "HMTEST0001")
check("message with a code links to booking and guest",
      c.execute("SELECT booking_id, guest_id, parse_state FROM message WHERE orig_txt LIKE 'RE:%'")
      .fetchone() == (b[11], b[10], "linked"))
c = new_db()
ingest(c, fxs("03", "10"))
b = booking(c, "HMTEST0002")
check("name + listing + dates matching exactly one booking links",
      c.execute("SELECT booking_id, parse_state FROM message WHERE orig_txt LIKE 'RE:%'")
      .fetchone() == (b[11], "linked"))
c = new_db()
ingest(c, fxs("10"))
check("code-less message first is unresolved", n(c, "SELECT parse_state FROM message") == "unresolved")
ingest(c, fxs("03"))
check("...and links when the booking arrives later", n(c, "SELECT parse_state FROM message WHERE orig_txt LIKE 'RE:%'") == "linked")
c = new_db()
r = ingest(c, fxs("08", "11"))
check("message matching no booking: unresolved and counted", r.unresolved == 1
      and n(c, "SELECT parse_state FROM message WHERE orig_txt LIKE 'RE:%'") == "unresolved")
c = new_db()
twin = lambda code, mid: eml("Reservation confirmed - Dan Twin arrives Mar 1",
                             res_body(code, "Dan Twin", NDOVU, "Mar 1, 2027", "Mar 3, 2027"), mid=mid)
ingest(c, [twin("HMTEST0010", "t1"), twin("HMTEST0011", "t2"),
           eml(f"RE: Reservation at {NDOVU} for Mar 1 - 3, 2027", "Hi",
               sender="Dan Twin via Airbnb <automated@airbnb.com>", mid="t3")])
check("message matching several bookings stays unresolved",
      n(c, "SELECT parse_state FROM message WHERE orig_txt LIKE 'RE:%'") == "unresolved")

print("Units:")
c = new_db()
r = ingest(c, fxs("12"))
b = booking(c, "HMTEST0005")
check("listing matching no unit: booking stored, no unit, counted unresolved",
      b and b[9] is None and r.unresolved == 1)

print("Unknown types and reprocess:")
c = new_db()
odd = eml("Booking verified - Gus Test", res_body("HMTEST0012", "Gus Test", NDOVU, "Jun 1, 2027", "Jun 4, 2027"), mid="odd")
r = ingest(c, fxs("13") + [odd])
check("unknown Airbnb type stored raw as unrecognised",
      r.unrecognised == 2 and n(c, "SELECT COUNT(*) FROM message WHERE parse_state='unrecognised'") == 2
      and booking(c, "HMTEST0012") is None)
rule = ("confirmed", re.compile(r"^Booking verified"))
airbnb.SUBJECT_RULES.append(rule)
try:
    out = store.reprocess(c, only_unrecognised=True)
finally:
    airbnb.SUBJECT_RULES.remove(rule)
b = booking(c, "HMTEST0012")
check("parser fix + reprocess links it to a new booking",
      b and b[0] == "confirmed" and b[1] == "2027-06-01" and out["recognised"] == 1
      and out["still_unrecognised"] == 1
      and n(c, "SELECT parse_state FROM message WHERE source_msg_id LIKE '%odd@%'") == "linked")
snap = snapshot(c)
store.reprocess(c, only_unrecognised=False)
check("reprocess --all is idempotent", snapshot(c) == snap)

print("Message ids, malformed and foreign mail:")
c = new_db()
ingest(c, fxs("01"))
r = ingest(c, fxs("01"))
check("same Message-ID again: duplicate, not stored", (r.duplicates, r.stored) == (1, 0)
      and n(c, "SELECT COUNT(*) FROM message") == 1)
c = new_db()
ev = airbnb.parse_email(fx("16"))
check("no Message-ID: id is SHA-256 of date, sender, subject, body",
      re.fullmatch(r"[0-9a-f]{64}", ev.source_msg_id) is not None)
ingest(c, fxs("16"))
r = ingest(c, fxs("16"))
check("...and the same mail is a duplicate on re-import", r.duplicates == 1)
c = new_db()
r = ingest(c, fxs("17", "01"))
check("malformed MIME: stored unrecognised, run continues, no error",
      r.error is None and r.unrecognised == 1 and booking(c, "HMTEST0001") is not None)
check("parse_email never raises on garbage (no sender: skipped)",
      airbnb.parse_email(b"\x00\xff garbage") is None)
c = new_db()
r = ingest(c, fxs("15", "01"))
check("non-Airbnb sender: skipped, counted, not stored",
      r.skipped == 1 and r.seen == 2 and n(c, "SELECT COUNT(*) FROM message") == 1
      and booking(c, "HMTEST0099") is None)

print("M1 sender authentication:")
forged = fx("18")
c = new_db()
r = ingest(c, [forged, fx("01")])
check("forged Airbnb sender (dkim=fail on top, a pass below): skipped from the mailbox",
      r.skipped == 1 and booking(c, "HMTEST0098") is None and n(c, "SELECT COUNT(*) FROM message") == 1)
for label, auth in [("no Authentication-Results", None),
                    ("topmost header from another authserv-id",
                     "Authentication-Results: mx.attacker.invalid; dkim=pass header.i=@airbnb.com"),
                    ("topmost header with no authserv-id",
                     "Authentication-Results: dkim=pass header.i=@airbnb.com"),
                    ("authserv-id that merely contains the trusted one",
                     "Authentication-Results: mx.google.com.evil.example; dkim=pass header.i=@airbnb.com"),
                    ("dkim pass for another domain",
                     "Authentication-Results: mx.google.com; dkim=pass header.i=@evil.example"),
                    ("dkim pass for a lookalike domain",
                     "Authentication-Results: mx.google.com; dkim=pass header.d=airbnb.com.evil.example"),
                    ("spf pass only",
                     "Authentication-Results: mx.google.com; spf=pass smtp.mailfrom=automated@airbnb.com"),
                    ("dkim=none then a lower pass",
                     "Authentication-Results: mx.google.com; dkim=none\nAuthentication-Results: x; dkim=pass header.i=@airbnb.com")]:
    c = new_db()
    r = ingest(c, [eml("Reservation confirmed - F Test arrives Jan 1",
                       res_body("HMTEST0090", "F Test", NDOVU, "Jan 1, 2027", "Jan 2, 2027"), auth=auth)])
    check(f"mailbox skips: {label}", r.skipped == 1 and booking(c, "HMTEST0090") is None)
c = new_db()
ingest(c, [eml("Reservation confirmed - S Test arrives Jan 1",
               res_body("HMTEST0091", "S Test", NDOVU, "Jan 1, 2027", "Jan 2, 2027"),
               auth="Authentication-Results: mx.google.com; dkim=pass header.d=mail.airbnb.com")])
check("dkim pass for an airbnb.com subdomain is accepted", booking(c, "HMTEST0091") is not None)
c = new_db()
r = run_once(c, EmlDirSource(FX))
check("folder source needs no authentication: the forged-looking file is imported",
      booking(c, "HMTEST0098") is not None and r.skipped == 1)
mbx = MailboxSource("imap.invalid", "u", "p")
check("MailboxSource and FakeMailbox both require authentication",
      mbx.require_auth and FakeMailbox().require_auth and not EmlDirSource(FX).require_auth)

print("M1b trusted authserv-id:")
check("authenticated: the default trusted authserv-id mx.google.com passes",
      authenticated(eml("s", "b")))
other = eml("s", "b", auth="Authentication-Results: mx.example.test; dkim=pass header.i=@airbnb.com")
check("authenticated: another authserv-id is rejected by default", not authenticated(other))
os.environ["PZ2_MAIL_AUTHSERV"] = "mx.example.test, mx2.example.test"
try:
    check("PZ2_MAIL_AUTHSERV adds a trusted authserv-id", authenticated(other))
    check("...and replaces the default", not authenticated(eml("s", "b")))
finally:
    del os.environ["PZ2_MAIL_AUTHSERV"]

print("M2 legacy cancellation baseline:")
def legacy_cancelled(c, date="2026-12-15"):
    gid = c.execute("INSERT INTO guest (fullname) VALUES ('Legacy Guest')").lastrowid
    c.execute("INSERT INTO bookings (guest_id, confirmation_code, status, source) "
              "VALUES (?, 'HMTEST0001', 'cancelled', 'manual')", (gid,))
    nid = c.execute("INSERT INTO t_notifications (notification_type) VALUES ('Cancellation')").lastrowid
    c.execute("INSERT INTO message (date, direction, orig_txt, t_notification_id) "
              "VALUES (?, 'IN', 'Canceled HMTEST0001', ?)", (date, nid))
    c.commit()
    # Replay 0003 and 0004 as an existing database would meet them.
    c.execute("DELETE FROM schema_migrations WHERE name LIKE '0003%' OR name LIKE '0004%'")
    c.execute("ALTER TABLE bookings DROP COLUMN state_baseline")
    c.commit()
    migrate.apply(c)
    check("0003 and 0004 are recorded once and never re-applied", migrate.apply(c) == [])
c = new_db()
legacy_cancelled(c)
check("migration 0004: a date-only cancellation becomes end of that day, flagged as baseline",
      c.execute("SELECT state_at, state_baseline FROM bookings").fetchone()
      == ("2026-12-15 23:59:59", 1))
c2 = new_db()
legacy_cancelled(c2, "2026-12-15T07:08:09+00:00")
check("migration 0004 normalises a full time to YYYY-MM-DD HH:MM:SS",
      c2.execute("SELECT state_at, state_baseline FROM bookings").fetchone()
      == ("2026-12-15 07:08:09", 1))
c3 = new_db()
legacy_cancelled(c3, "2026-12-15T06:00:00-03:00")
check("migration 0004 converts an offset time to UTC",
      c3.execute("SELECT state_at FROM bookings").fetchone()[0] == "2026-12-15 09:00:00")
c4 = new_db()
legacy_cancelled(c4)
c4.execute("DELETE FROM schema_migrations WHERE name LIKE '0004%'")
c4.execute("ALTER TABLE bookings DROP COLUMN state_baseline")
c4.execute("UPDATE bookings SET state_at = '2026-12-15'")  # as the earlier 0003 left it
c4.commit()
migrate.apply(c4)
check("a database that already ran 0003 gets the baseline column and flag from 0004",
      c4.execute("SELECT state_at, state_baseline FROM bookings").fetchone()
      == ("2026-12-15 23:59:59", 1))
c5 = new_db()
legacy_cancelled(c5)
# The state a database left by the short-lived 0003 that added the column
# itself: 0003 recorded, state_baseline present and set, 0004 not yet run.
c5.execute("DELETE FROM schema_migrations WHERE name LIKE '0004%'")
c5.execute("UPDATE bookings SET state_at = '2026-12-15 23:59:59', state_baseline = 1")
c5.commit()
check("a database that already has state_baseline still upgrades through 0004",
      migrate.apply(c5) == ["0004_booking_state_baseline_flag.sql"]
      and c5.execute("SELECT state_at, state_baseline FROM bookings").fetchone()
      == ("2026-12-15 23:59:59", 1))
ingest(c, fxs("01"))
b = booking(c, "HMTEST0001")
check("older confirmation does not reinstate a migrated cancellation", b[0] == "cancelled" and b[6] == "2026-12-15 23:59:59")
check("...but its details and message are still applied",
      b[1] == "2027-01-10" and n(c, "SELECT COUNT(*) FROM message WHERE parse_state = 'linked'") == 1)
ingest(c, fxs("01"))
check("...and a repeat run is stable", booking(c, "HMTEST0001")[0] == "cancelled")
ingest(c, [eml("Reservation confirmed - Legacy Guest arrives Jan 10",
               res_body("HMTEST0001", "Legacy Guest", NDOVU, "Jan 10, 2027", "Jan 14, 2027"),
               date="Sat, 19 Dec 2026 09:00:00 +0300", mid="newer")])
b = booking(c, "HMTEST0001")
check("a newer confirmation does reinstate it", b[0] == "confirmed" and b[6] == "2026-12-19 06:00:00")
check("...and the baseline flag is cleared",
      n(c, "SELECT state_baseline FROM bookings") == 0)
ingest(c, [eml("Canceled: Reservation HMTEST0001 for " + NDOVU, "x",
               date="Sun, 20 Dec 2026 09:00:00 +0300", mid="after")])
ingest(c, [eml("Reservation confirmed - Legacy Guest arrives Jan 10",
               res_body("HMTEST0001", "Legacy Guest", NDOVU, "Jan 10, 2027", "Jan 14, 2027"),
               date="Sat, 19 Dec 2026 09:00:00 +0300", mid="newer")])
check("after an override, later imports are ordinary events (latest event wins)",
      booking(c, "HMTEST0001")[0] == "cancelled")
# M2: same-day confirmation vs date-only legacy cancellation (conf at 06:00 UTC on 12-15)
c = new_db()
legacy_cancelled(c)
ingest(c, [eml("Reservation confirmed - Legacy Guest arrives Jan 10",
               res_body("HMTEST0001", "Legacy Guest", NDOVU, "Jan 10, 2027", "Jan 14, 2027"),
               date="Tue, 15 Dec 2026 09:00:00 +0300", mid="sameday")])
check("a same-day confirmation does not reinstate a date-only legacy cancellation",
      booking(c, "HMTEST0001")[0] == "cancelled")
ingest(c, [eml("Reservation confirmed - Legacy Guest arrives Jan 10",
               res_body("HMTEST0001", "Legacy Guest", NDOVU, "Jan 10, 2027", "Jan 14, 2027"),
               date="Wed, 16 Dec 2026 09:00:00 +0300", mid="nextday")])
check("a next-day confirmation does", booking(c, "HMTEST0001")[0] == "confirmed")
# M3: exact-equal timestamp must not beat the baseline
c = new_db()
legacy_cancelled(c, "2026-12-15T06:00:00+00:00")
ingest(c, [eml("Reservation confirmed - Legacy Guest arrives Jan 10",
               res_body("HMTEST0001", "Legacy Guest", NDOVU, "Jan 10, 2027", "Jan 14, 2027"),
               date="Tue, 15 Dec 2026 09:00:00 +0300", mid="equal")])
check("a confirmation with exactly the baseline timestamp does not reinstate",
      booking(c, "HMTEST0001")[0] == "cancelled" and n(c, "SELECT state_baseline FROM bookings") == 1)
c = new_db()
legacy_cancelled(c)
c.execute("UPDATE bookings SET state_at = NULL, state_baseline = 0")
c.commit()
ingest(c, fxs("01"))
check("a NULL baseline is older than every event", booking(c, "HMTEST0001")[0] == "confirmed")
c = new_db()
ingest(c, fxs("01", "02"))
ingest(c, [eml("Canceled: Reservation HMTEST0001 for " + NDOVU, "x", date="Tue, 15 Dec 2026 09:00:00 +0300", mid="late")])
check("event-derived state_at is not a baseline: a late-arriving older cancellation still counts",
      booking(c, "HMTEST0001")[0] == "cancelled")

print("M3 failed reconciliation is retried:")
c = new_db()
orig = store.reconcile
calls = []
def flaky_reconcile(conn, codes):
    calls.append(set(codes))
    if len(calls) == 1:
        raise RuntimeError("boom")
    return orig(conn, codes)
store.reconcile = flaky_reconcile
try:
    r1 = ingest(c, fxs("01"))
    failed_state = (booking(c, "HMTEST0001"), n(c, "SELECT parse_state FROM message"))
    r2 = ingest(c, [])
finally:
    store.reconcile = orig
check("reconcile raised: error recorded, booking missing, message stored unresolved",
      r1.error and "boom" in r1.error and failed_state == (None, "unresolved"))
check("next (empty) run heals it", r2.error is None and booking(c, "HMTEST0001") is not None
      and n(c, "SELECT parse_state FROM message") == "linked")

print("M4 failed IMAP FETCH:")
class FakeConn:
    fetch_ok = False
    def __init__(self, *a, **k): pass
    def login(self, u, p): return "OK", [b""]
    def select(self, f, readonly=False): return "OK", [b"2"]
    def response(self, name): return name, [b"7"]
    def uid(self, cmd, *a):
        if cmd == "SEARCH":
            return "OK", [b"1 2"]
        if a[0] == b"1":
            return "OK", [(b"1 (BODY[] {9}", fx("01")), b")"]
        return ("OK", [(b"2 (BODY[] {9}", fx("03")), b")"]) if FakeConn.fetch_ok else ("NO", [None])
    def logout(self): return "BYE", [b""]
real_ssl = imaplib.IMAP4_SSL
imaplib.IMAP4_SSL = FakeConn
try:
    c = new_db()
    mbx = MailboxSource("imap.invalid", "u", "p")
    r = run_once(c, mbx)
    check("a FETCH that is not OK: run records the error, earlier mail kept",
          r.error and "cannot fetch" in r.error and r.stored == 1)
    check("...and that UID is not remembered as seen", mbx._seen == {b"1"})
    FakeConn.fetch_ok = True
    r = run_once(c, mbx)
    check("...so the next poll fetches it", r.error is None and r.stored == 1
          and booking(c, "HMTEST0002") is not None)
finally:
    imaplib.IMAP4_SSL = real_ssl

print("M5 code-less message links follow the current bookings:")
c = new_db()
twin = lambda code, mid: eml("Reservation confirmed - Dan Twin arrives Mar 1",
                             res_body(code, "Dan Twin", NDOVU, "Mar 1, 2027", "Mar 3, 2027"), mid=mid)
msg = eml(f"RE: Reservation at {NDOVU} for Mar 1 - 3, 2027", "Hi",
          sender="Dan Twin via Airbnb <automated@airbnb.com>", mid="t3")
ingest(c, [twin("HMTEST0010", "t1")])
ingest(c, [msg])
mstate = lambda: c.execute("SELECT parse_state, booking_id, guest_id FROM message WHERE orig_txt LIKE 'RE:%'").fetchone()
check("one matching booking: message linked", mstate()[0] == "linked")
ingest(c, [twin("HMTEST0011", "t2")])
check("a second equally matching booking arrives: link dropped, unresolved, ids cleared",
      mstate() == ("unresolved", None, None))
c2 = new_db()
ingest(c2, [twin("HMTEST0010", "t1"), msg, twin("HMTEST0011", "t2")])
check("same end state as one run", snapshot(c) == snapshot(c2))
c = new_db()
ingest(c, fxs("03", "10"))
b = booking(c, "HMTEST0002")
check("coded messages are never unlinked by the sweep",
      n(c, "SELECT COUNT(*) FROM message WHERE parse_state = 'linked'") == 2)
ingest(c, [eml("Reservation altered - Ben Sample", res_body("HMTEST0002", "Ben Sample", "Pumzika-Tu - Klipspringer suite", "Feb 4, 2027", "Feb 7, 2027"),
             date="Sat, 19 Dec 2026 09:00:00 +0300", mid="alt")])
check("an alteration moving the stay drops the obsolete link of a code-less message",
      n(c, "SELECT parse_state FROM message WHERE orig_txt LIKE 'RE:%'") == "unresolved")
c = new_db()
ingest(c, fxs("01", "09"))
ingest(c, fxs("08"))
check("a message carrying a code stays linked", n(c, "SELECT parse_state FROM message WHERE orig_txt LIKE 'RE:%'") == "linked")

print("M6 a confirmation with a code but no fields:")
c = new_db()
bare = eml("Reservation confirmed - Bare Test arrives Jan 1", "Confirmation code: HMTEST0020", mid="bare")
r = ingest(c, [bare, eml("Reservation confirmed - Ok Test arrives Jan 1",
                         res_body("HMTEST0021", "Ok Test", NDOVU, "Jan 1, 2027", "Jan 2, 2027"), mid="ok")])
check("no error, the valid booking in the same run is reconciled",
      r.error is None and booking(c, "HMTEST0021")[1] == "2027-01-01")
check("...and the bare one still gets a booking", booking(c, "HMTEST0020") is not None)

print("M7 booking date and guest name:")
fw, rv = new_db(), new_db()
ingest(fw, fxs("01", "02"))
ingest(rv, fxs("02"))
ingest(rv, fxs("01"))
check("booking_date is the confirmation's date in either run order",
      booking(fw, "HMTEST0001")[13] == booking(rv, "HMTEST0001")[13] == "2026-12-14")
ren = lambda: eml("Reservation altered - Amina Test", res_body("HMTEST0001", "Amina Renamed", NDOVU, "Jan 11, 2027", "Jan 15, 2027"),
                  date="Thu, 17 Dec 2026 09:00:00 +0300", mid="ren")
ingest(fw, [ren()])
ingest(rv, [ren()])
check("name follows the latest alteration in either order",
      booking(fw, "HMTEST0001")[8] == booking(rv, "HMTEST0001")[8] == "Amina Renamed")
c = new_db()
ingest(c, fxs("01"))
b = booking(c, "HMTEST0001")
c.execute("INSERT INTO bookings (guest_id, confirmation_code, source) VALUES (?, 'HMLEGACY01', 'manual')", (b[10],))
c.commit()
ingest(c, [ren()])
check("a guest row shared with another booking is never renamed", booking(c, "HMTEST0001")[8] == "Amina Test")
c = new_db()
gid = c.execute("INSERT INTO guest (fullname) VALUES ('Hand Edited')").lastrowid
c.execute("INSERT INTO bookings (guest_id, confirmation_code, source, booking_date) VALUES (?, 'HMTEST0001', 'manual', '2020-01-01')", (gid,))
c.commit()
ingest(c, fxs("01"))
b = booking(c, "HMTEST0001")
check("a manually maintained booking keeps its guest name and booking date",
      b[8] == "Hand Edited" and b[13] == "2020-01-01")

print("M8 cross-year ranges:")
check("'Dec 30 - Jan 2, 2027' is 2026-12-30 to 2027-01-02",
      airbnb.parse_range("Dec 30 - Jan 2, 2027", 2026) == ("2026-12-30", "2027-01-02"))
check("'Dec 30, 2026 - Jan 2' is 2026-12-30 to 2027-01-02",
      airbnb.parse_range("Dec 30, 2026 - Jan 2", 2026) == ("2026-12-30", "2027-01-02"))
check("'Dec 30 - Jan 2' (no year) still rolls over",
      airbnb.parse_range("Dec 30 - Jan 2", 2026) == ("2026-12-30", "2027-01-02"))
check("same-year ranges unchanged", airbnb.parse_range("Jan 10 - 14, 2027", 2026) == ("2027-01-10", "2027-01-14"))

print("Non-email source:")
c1, c2 = new_db(), new_db()
ingest(c1, fxs("01"))
e = ReservationEvent(kind="confirmed", confirmation_code="HMTEST0001", guest_name="Amina Test",
                     listing_name=NDOVU, check_in="2027-01-10", check_out="2027-01-14", party=2,
                     guest_paid=52000, payout=44200, currency="KES",
                     occurred_at="2026-12-14 06:00:00", source_msg_id="evt-1", text="API confirmation")
r = run_once(c2, FakeEventSource([e]))
check("FakeEventSource booking identical to the email one", booking(c1, "HMTEST0001")[:9] == booking(c2, "HMTEST0001")[:9]
      and r.error is None)
check("...raw_source holds the event, message linked",
      n(c2, "SELECT parse_state FROM message") == "linked")
r = run_once(c2, FakeEventSource([e]))
check("...and a repeat is a duplicate", r.duplicates == 1)

print("Failures and settings:")
c = new_db()
r = run_once(c, FakeMailbox(error=ConnectionRefusedError("imap down")))
check("unreachable server: error recorded, nothing raised",
      r.error and "imap down" in r.error and n(c, "SELECT error FROM ingest_run") == r.error)
check("fetch exits 1 on a recorded error",
      main(["fetch"], source=FakeMailbox(error=OSError("login failed")), connect=lambda: new_db()) == 1)
c = new_db()
r = run_once(c, FakeMailbox(fxs("01", "03"), error=OSError("dropped"), fail_after=1))
check("failure part-way keeps what was read", r.error and r.stored == 1 and booking(c, "HMTEST0001"))
env = {k: os.environ.pop(k) for k in list(os.environ) if k.startswith("PZ2_MAIL_")}
check("mail settings unset: default_source is None", default_source() is None)
err = io.StringIO()
with contextlib.redirect_stderr(err):
    code = main(["fetch"], connect=lambda: new_db())
check("fetch with no settings exits 2 with a message", code == 2 and "PZ2_MAIL_USER" in err.getvalue())
os.environ.update(PZ2_MAIL_USER="u@example.com", PZ2_MAIL_PASSWORD="pw")
s = default_source()
check("settings set: MailboxSource, default host and folder, no connection made",
      isinstance(s, MailboxSource) and s.host == "imap.gmail.com" and s.folder == "INBOX")
for k in ("PZ2_MAIL_USER", "PZ2_MAIL_PASSWORD"):
    del os.environ[k]
os.environ.update(env)

print("Delivery order and repeat import:")
allraw = [open(os.path.join(FX, f), "rb").read() for f in sorted(os.listdir(FX))]
a, b2, b3, b4 = new_db(), new_db(), new_db(), new_db()
ingest(a, allraw)
ingest(b2, list(reversed(allraw)))
for raw in reversed(allraw):
    ingest(b3, [raw])
ingest(b4, allraw)
ingest(b4, allraw)
sa = snapshot(a)
check("reversed order, one run: same state", snapshot(b2) == sa)
check("reversed order, one mail per run: same state", snapshot(b3) == sa)
check("imported twice: same state", snapshot(b4) == sa)
bk = {r[0]: r for r in sa[0]}
check("whole folder resolves as designed",
      len(bk) == 6 and bk["HMTEST0001"][1:4] == ("confirmed", "2027-01-11", "2027-01-15")
      and bk["HMTEST0002"][1] == "confirmed" and bk["HMTEST0003"][1] == "cancelled"
      and bk["HMTEST0005"][8] is None)
check("an alteration that renames the guest wins in every order", bk["HMTEST0003"][7] == "Cara Renamed")
check("booking_date is the earliest confirmation's date in every order",
      bk["HMTEST0003"][9] == "2026-12-15" and bk["HMTEST0001"][9] == "2026-12-14")
states = dict(n_ for n_ in a.execute("SELECT parse_state, COUNT(*) FROM message GROUP BY parse_state"))
check("message states: 2 unrecognised, 1 unresolved", states.get("unrecognised") == 2 and states.get("unresolved") == 1)

print("CLI:")
c = new_db()
mb = FakeMailbox(fxs("01"))
slept = []
def fake_sleep(s):
    slept.append(s)
    mb.messages.append(fx("03"))
out = io.StringIO()
with contextlib.redirect_stdout(out):
    code = main(["watch", "--every", "7", "--max-cycles", "2"], source=mb, sleep=fake_sleep, connect=lambda: c)
check("watch --max-cycles 2 picks up a message added between cycles",
      code == 0 and slept == [7] and booking(c, "HMTEST0002") is not None
      and n(c, "SELECT COUNT(*) FROM ingest_run") == 2)
class Flaky(FakeMailbox):
    calls = 0
    def _raws(self):
        Flaky.calls += 1
        if Flaky.calls == 1:
            raise OSError("blip")
        yield from super()._raws()
c = new_db()
with contextlib.redirect_stdout(io.StringIO()):
    main(["watch", "--every", "1", "--max-cycles", "2"], source=Flaky(fxs("01")), sleep=lambda s: None, connect=lambda: c)
check("watch survives a failed poll and retries",
      [r[0] is not None for r in c.execute("SELECT error FROM ingest_run ORDER BY id")] == [True, False]
      and booking(c, "HMTEST0001") is not None)

import tempfile
tmp = tempfile.mkdtemp()
dbf = os.path.join(tmp, "t.sqlite3")
c = new_db()
disk = sqlite3.connect(dbf)
c.backup(disk)
disk.close()
with contextlib.redirect_stdout(io.StringIO()) as o:
    code = main(["import", FX, "--dry-run"], connect=lambda: sqlite3.connect(dbf))
d = sqlite3.connect(dbf)
check("import --dry-run prints counts and writes nothing",
      code == 0 and "confirmed" in o.getvalue() and n(d, "SELECT COUNT(*) FROM message") == 0
      and n(d, "SELECT COUNT(*) FROM ingest_run") == 0)
with contextlib.redirect_stdout(io.StringIO()):
    code = main(["import", FX], connect=lambda: sqlite3.connect(dbf))
d = sqlite3.connect(dbf)
check("import stores the folder", code == 0 and n(d, "SELECT COUNT(*) FROM bookings") == 7)
with contextlib.redirect_stdout(io.StringIO()) as o:
    code = main(["reprocess", "--all"], connect=lambda: sqlite3.connect(dbf))
check("reprocess CLI runs", code == 0 and "examined" in o.getvalue())
with contextlib.redirect_stdout(io.StringIO()) as o:
    code = main(["calibrate", FX])
txt = o.getvalue()
check("calibrate prints counts by kind", code == 0 and "confirmed: " in txt and "unrecognised: 2" in txt)
check("calibrate prints no guest names, codes or listings",
      not re.search(r"Amina|Ben|Cara|Zed|HMTEST|Ndovu|Gus", txt))

print(f"\n{passed} checks passed")
