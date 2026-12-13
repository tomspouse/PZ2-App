-- 0001: RMS tables (already on John's master DB), rooms and units, ingest
-- columns, and the one cancellation rule (bookings.status).
-- Run by migrate.py inside a transaction: no BEGIN/COMMIT here.

CREATE TABLE IF NOT EXISTS t_notifications (
  id INTEGER PRIMARY KEY,
  notification_type TEXT NOT NULL UNIQUE,
  example_subject TEXT,
  current_msg_cat TEXT
);
CREATE TABLE IF NOT EXISTS msg_cat (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL UNIQUE,
  description TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS bookings (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  guest_id INTEGER REFERENCES guest(id),
  booking_date TEXT,
  num_coming INTEGER,
  check_in TEXT,
  check_out TEXT,
  suite TEXT,
  airbnb_booking_ref TEXT,
  guest_paid INTEGER,
  earnings TEXT,
  host_payout INTEGER,
  date_pmt_sent TEXT,
  currency_id INTEGER REFERENCES currency(id),
  confirmation_code TEXT UNIQUE,
  date_pmt_rx TEXT
);
CREATE TABLE IF NOT EXISTS message (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  date TEXT NOT NULL DEFAULT (date('now')),
  guest_id INTEGER REFERENCES guest(id),
  direction TEXT NOT NULL CHECK (direction IN ('IN','OUT')),
  booking_id INTEGER REFERENCES bookings(id),
  msg_cat_id INTEGER REFERENCES msg_cat(id),
  orig_txt TEXT,
  eng_txt TEXT,
  gmail_thread_id TEXT,
  t_notification_id INTEGER REFERENCES t_notifications(id)
);

-- Rooms, and units (one room, or a set of rooms let together).
CREATE TABLE IF NOT EXISTS room (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL UNIQUE,
  beds INTEGER,
  max_guests INTEGER,
  is_active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS unit (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL UNIQUE,
  airbnb_listing_name TEXT UNIQUE,
  is_active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS unit_room (
  unit_id INTEGER NOT NULL REFERENCES unit(id),
  room_id INTEGER NOT NULL REFERENCES room(id),
  PRIMARY KEY (unit_id, room_id)
);

-- One row per mail-import run.
CREATE TABLE IF NOT EXISTS ingest_run (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  started_at TEXT NOT NULL,
  finished_at TEXT,
  source TEXT,
  seen INTEGER NOT NULL DEFAULT 0,
  stored INTEGER NOT NULL DEFAULT 0,
  duplicates INTEGER NOT NULL DEFAULT 0,
  unrecognised INTEGER NOT NULL DEFAULT 0,
  skipped INTEGER NOT NULL DEFAULT 0,
  unresolved INTEGER NOT NULL DEFAULT 0,
  error TEXT
);

-- New booking and message columns.
ALTER TABLE bookings ADD COLUMN unit_id INTEGER REFERENCES unit(id);
ALTER TABLE bookings ADD COLUMN status TEXT NOT NULL DEFAULT 'confirmed'
  CHECK (status IN ('confirmed','cancelled'));
ALTER TABLE bookings ADD COLUMN source TEXT DEFAULT 'manual'
  CHECK (source IN ('airbnb_email','direct','manual'));
ALTER TABLE bookings ADD COLUMN state_at TEXT;
ALTER TABLE message ADD COLUMN source_msg_id TEXT;
ALTER TABLE message ADD COLUMN channel TEXT DEFAULT 'email'
  CHECK (channel IN ('email','chat','manual'));
ALTER TABLE message ADD COLUMN raw_source BLOB;
ALTER TABLE message ADD COLUMN parse_state TEXT
  CHECK (parse_state IN ('linked','unresolved','unrecognised'));
CREATE UNIQUE INDEX IF NOT EXISTS idx_message_source_msg_id
  ON message(source_msg_id);

-- Backfill: the old message-text cancellation rule becomes bookings.status.
UPDATE bookings SET status = 'cancelled'
WHERE confirmation_code IS NOT NULL
  AND EXISTS (
    SELECT 1 FROM message cm
    JOIN t_notifications cn ON cn.id = cm.t_notification_id
    WHERE cn.notification_type = 'Cancellation'
      AND cm.orig_txt LIKE '%' || bookings.confirmation_code || '%');

-- Backfill: units whose name matches the booking's suite (none on a fresh DB).
UPDATE bookings SET unit_id = (SELECT u.id FROM unit u WHERE u.name = bookings.suite)
WHERE unit_id IS NULL AND suite IS NOT NULL;

-- After-check: should list the new tables.
SELECT name FROM sqlite_master WHERE type = 'table'
  AND name IN ('room','unit','unit_room','ingest_run');
