"""Migration runner and migration 0001: ordering, idempotence, atomicity,
the cancellation backfill and the shared-room invariant. Offline, tmp DBs."""
import os
import sqlite3
import tempfile

import migrate

passed = 0


def check(label, cond):
    global passed
    assert cond, f"FAILED: {label}"
    passed += 1
    print(f"  ok - {label}")


def fresh() -> sqlite3.Connection:
    """In-memory DB with the base schema (no RMS tables)."""
    c = sqlite3.connect(":memory:")
    c.execute("PRAGMA foreign_keys = ON")
    c.executescript(open("schema_for_tests.sql").read())
    return c


def tables(c):
    return {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def cols(c, t):
    return {r[1] for r in c.execute(f"PRAGMA table_info({t})")}


print("Runner on a tmp migrations dir:")
d = tempfile.mkdtemp()
open(os.path.join(d, "0002_b.sql"), "w").write("CREATE TABLE b (x INTEGER);")
open(os.path.join(d, "0001_a.sql"), "w").write("CREATE TABLE a (x INTEGER);")
c = fresh()
check("applies in name order", migrate.apply(c, d) == ["0001_a.sql", "0002_b.sql"])
check("second apply is a no-op", migrate.apply(c, d) == [])
check("ledger holds both names",
      [r[0] for r in c.execute("SELECT name FROM schema_migrations ORDER BY name")]
      == ["0001_a.sql", "0002_b.sql"])

d2 = tempfile.mkdtemp()
bad = os.path.join(d2, "0001_bad.sql")
open(bad, "w").write("CREATE TABLE ok_table (x INTEGER);\nINSERT INTO nowhere VALUES (1);")
c = fresh()
try:
    migrate.apply(c, d2)
    raised = False
except sqlite3.Error:
    raised = True
check("failing statement raises", raised)
check("...leaves no schema change", "ok_table" not in tables(c))
check("...and no ledger row", c.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0] == 0)
open(bad, "w").write("CREATE TABLE ok_table (x INTEGER);")
check("fixed retry succeeds", migrate.apply(c, d2) == ["0001_bad.sql"] and "ok_table" in tables(c))

print("ADD COLUMN IF NOT EXISTS (SQLite lacks it; the runner provides it):")
d3 = tempfile.mkdtemp()
open(os.path.join(d3, "0001_t.sql"), "w").write("CREATE TABLE t (x INTEGER);")
open(os.path.join(d3, "0002_col.sql"), "w").write(
    "-- comment naming ALTER TABLE t ADD COLUMN IF NOT EXISTS y is ignored\n"
    "alter table t add column if not exists y INTEGER NOT NULL DEFAULT 7;\n"
    "UPDATE t SET x = 1;")
c = fresh()
check("absent column is added with its definition",
      migrate.apply(c, d3) == ["0001_t.sql", "0002_col.sql"] and "y" in cols(c, "t")
      and c.execute("SELECT dflt_value FROM pragma_table_info('t') WHERE name = 'y'").fetchone()[0] == "7")
c = fresh()
c.execute("CREATE TABLE t (x INTEGER, y INTEGER)")
open(os.path.join(d3, "0001_t.sql"), "w").write("CREATE TABLE IF NOT EXISTS t (x INTEGER);")
check("existing column is skipped and the rest of the file still runs",
      migrate.apply(c, d3) == ["0001_t.sql", "0002_col.sql"])
d5 = tempfile.mkdtemp()
open(os.path.join(d5, "0001_same_line.sql"), "w").write(
    "ALTER TABLE t ADD COLUMN IF NOT EXISTS y INTEGER; UPDATE t SET x = 5;")
c = fresh()
c.execute("CREATE TABLE t (x INTEGER, y INTEGER)")
c.execute("INSERT INTO t (x) VALUES (0)")
migrate.apply(c, d5)
check("a skipped column does not swallow a statement on the same line",
      c.execute("SELECT x FROM t").fetchone()[0] == 5)
d6 = tempfile.mkdtemp()
open(os.path.join(d6, "0001_in_comment.sql"), "w").write(
    "/* example:\nALTER TABLE t ADD COLUMN IF NOT EXISTS y INTEGER;\n*/\nUPDATE t SET x = 6;")
c = fresh()
c.execute("CREATE TABLE t (x INTEGER, y INTEGER)")
c.execute("INSERT INTO t (x) VALUES (0)")
migrate.apply(c, d6)
check("a skip inside a block comment leaves the comment intact",
      c.execute("SELECT x FROM t").fetchone()[0] == 6)
d4 = tempfile.mkdtemp()
open(os.path.join(d4, "0001_plain.sql"), "w").write(
    "CREATE TABLE p (x INTEGER, y INTEGER);\nALTER TABLE p ADD COLUMN y INTEGER;")
c = fresh()
try:
    migrate.apply(c, d4)
    plain_raised = False
except sqlite3.Error:
    plain_raised = True
check("a plain ADD COLUMN of an existing column still fails (no silent skip)", plain_raised)

print("Migration 0001 on a fresh DB:")
c = fresh()
names = migrate.apply(c)
check("0001 applied", names and names[0] == "0001_rooms_units_ingest.sql")
check("tables exist", {"t_notifications", "msg_cat", "bookings", "message", "room", "unit",
                       "unit_room", "ingest_run", "schema_migrations"} <= tables(c))
check("booking columns", {"unit_id", "status", "source", "state_at"} <= cols(c, "bookings"))
check("message columns", {"source_msg_id", "channel", "raw_source", "parse_state"} <= cols(c, "message"))
check("ingest_run columns", {"started_at", "finished_at", "source", "seen", "stored", "duplicates",
                             "unrecognised", "skipped", "unresolved", "error"} <= cols(c, "ingest_run"))
c.execute("INSERT INTO bookings (confirmation_code) VALUES ('HMA')")
check("status defaults to confirmed",
      c.execute("SELECT status FROM bookings").fetchone()[0] == "confirmed")
try:
    c.execute("UPDATE bookings SET status='bogus'")
    check("status CHECK rejects bad value", False)
except sqlite3.IntegrityError:
    check("status CHECK rejects bad value", True)
c.execute("INSERT INTO message (direction, source_msg_id) VALUES ('IN', 'm1')")
try:
    c.execute("INSERT INTO message (direction, source_msg_id) VALUES ('IN', 'm1')")
    check("source_msg_id unique", False)
except sqlite3.IntegrityError:
    check("source_msg_id unique", True)

print("Migration 0001 on an existing RMS DB (John's shape) with backfill:")
c = fresh()
c.executescript("""
CREATE TABLE t_notifications (id INTEGER PRIMARY KEY, notification_type TEXT NOT NULL UNIQUE,
  example_subject TEXT, current_msg_cat TEXT);
CREATE TABLE msg_cat (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE,
  description TEXT NOT NULL);
CREATE TABLE bookings (id INTEGER PRIMARY KEY AUTOINCREMENT, guest_id INTEGER, booking_date TEXT,
  num_coming INTEGER, check_in TEXT, check_out TEXT, suite TEXT, airbnb_booking_ref TEXT,
  guest_paid INTEGER, earnings TEXT, host_payout INTEGER, date_pmt_sent TEXT, currency_id INTEGER,
  confirmation_code TEXT UNIQUE, date_pmt_rx TEXT);
CREATE TABLE message (id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT NOT NULL DEFAULT (date('now')),
  guest_id INTEGER, direction TEXT NOT NULL CHECK (direction IN ('IN','OUT')), booking_id INTEGER,
  msg_cat_id INTEGER, orig_txt TEXT, eng_txt TEXT, gmail_thread_id TEXT, t_notification_id INTEGER);
INSERT INTO t_notifications (id, notification_type) VALUES (11, 'Cancellation'), (2, 'Confirmed');
INSERT INTO bookings (id, suite, confirmation_code) VALUES (1, 'Ndovu', 'HMKEEP0001'),
  (2, 'Klipspringer', 'HMGONE0002');
INSERT INTO message (direction, orig_txt, t_notification_id)
  VALUES ('IN', 'Canceled: Reservation HMGONE0002 for 2 nights', 11),
         ('IN', 'Reservation HMKEEP0001 confirmed', 2);
""")
migrate.apply(c)
st = dict(c.execute("SELECT confirmation_code, status FROM bookings"))
check("cancellation message backfills status",
      st == {"HMKEEP0001": "confirmed", "HMGONE0002": "cancelled"})

print("Occupancy invariant:")
c = fresh()
migrate.apply(c)
c.executescript("""
INSERT INTO room (id, name) VALUES (1, 'Ndovu'), (2, 'Klipspringer');
INSERT INTO unit (id, name) VALUES (1, 'Ndovu'), (2, 'Ndovu + Klipspringer');
INSERT INTO unit_room (unit_id, room_id) VALUES (1, 1), (2, 1), (2, 2);
""")
rows = c.execute("""SELECT u2.name FROM unit_room a JOIN unit_room b ON a.room_id = b.room_id
                    AND a.unit_id <> b.unit_id JOIN unit u2 ON u2.id = b.unit_id
                    WHERE a.unit_id = 1""").fetchall()
check("pair unit shares a room with its single", rows == [("Ndovu + Klipspringer",)])

print(f"{passed} checks passed")
