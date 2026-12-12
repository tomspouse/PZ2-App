-- Phase 2 migration — run ONCE on the master database, from the Terminal:
--
--     sqlite3 ~/IMS_dev/data/pz2_ims.sqlite3 < migration_phase2.sql
--
-- What it does:
--   1. Adds guest.preferred_currency and guest.notes (the Guest Entry
--      Screen in the Phase 2 spec has both boxes; the schema had neither).
--   2. Seeds the currency and category lists IF they are empty — existing
--      rows are left untouched (INSERT OR IGNORE).
--
-- Running it a second time will stop with "duplicate column name" — that
-- is harmless and simply means it has already been applied.

PRAGMA foreign_keys = ON;

ALTER TABLE guest ADD COLUMN preferred_currency TEXT REFERENCES currency(code);
ALTER TABLE guest ADD COLUMN notes TEXT;

INSERT OR IGNORE INTO currency (code) VALUES
  ('KES'), ('USD'), ('GBP'), ('EUR'), ('AED'), ('INR');

INSERT OR IGNORE INTO category (name) VALUES
  ('Accommodation'), ('Transport'), ('Chef'), ('Guest shopping'),
  ('Sale of food'), ('Sale of drinks'), ('Sale of Activities'),
  ('Cleaning Service Charge'), ('Courtesy Discount'), ('Sundry');
