-- Demo-only DDL for the RMS tables (Airbnb bookings and messages).
-- They live in John's real database but not in schema_for_tests.sql.
-- Used ONLY by seed_demo.py to build a synthetic demo DB; never run this
-- against a real database. Shapes match the test_dbbrowser.py fixtures.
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
