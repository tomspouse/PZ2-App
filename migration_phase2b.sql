-- Phase 2 revision B — run ONCE, AFTER migration_phase2.sql, from the
-- Terminal:
--
--     sqlite3 ~/IMS_dev/data/pz2_ims.sqlite3 < migration_phase2b.sql
--
-- What it does:
--   1. Adds the price_list.name column (small item name, optional).
--   2. Replaces the unit_of_measure codes: the old Piece/Service/NIU
--      list becomes PC, EA, BO, BX, CR, HUR, NET (no default, blank
--      allowed). Because the allowed list lives in a CHECK constraint,
--      the table must be rebuilt — ids and all data are preserved.
--   3. Makes tourism_levy_applicable DEFAULT 'Y' in the rebuilt table.
--
-- >>> CHECK THE MAPPING FIRST <<<
-- Existing rows hold the old words and are converted like this:
--        'Piece'   ->  'PC'
--        'Service' ->  'HUR'
--        anything else (e.g. 'NIU') -> blank
-- If your Service items should become something other than HUR, edit
-- the two CASE lines below before running. To see what you have:
--        SELECT DISTINCT unit_of_measure FROM price_list;
--
-- (invoice_lines still carries the old CHECK; it is rebuilt in the
-- invoicing phase, where it can be done with the invoice screens
-- in front of us. Historic rows are untouched either way.)
--
-- Running this file a second time is harmless-but-noisy: it will stop
-- at the first CREATE with "table price_list_new already exists" or
-- similar; that just means it has already been applied.

PRAGMA foreign_keys = OFF;
BEGIN TRANSACTION;

CREATE TABLE price_list_new (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  menuref TEXT NOT NULL UNIQUE,
  name TEXT,
  category_id INTEGER NOT NULL REFERENCES category(id),
  description TEXT NOT NULL,
  image BLOB,
  price INTEGER NOT NULL,
  is_active TEXT NOT NULL DEFAULT 'Y' CHECK (is_active IN ('Y','N')),
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  created_by INTEGER REFERENCES users(id),
  deactivated_at TEXT,
  deactivated_by INTEGER REFERENCES users(id),
  unit_of_measure TEXT CHECK
    (unit_of_measure IN ('PC','EA','BO','BX','CR','HUR','NET')),
  tax_type TEXT NOT NULL DEFAULT 'no_vat'
    CHECK (tax_type IN ('no_vat','standard_16')),
  tourism_levy_applicable TEXT NOT NULL DEFAULT 'Y'
    CHECK (tourism_levy_applicable IN ('Y','N')),
  pending_price INTEGER,
  proposed_by INTEGER REFERENCES users(id),
  proposed_at TEXT,
  decided_by INTEGER REFERENCES users(id),
  decided_at TEXT,
  pending_deactivation TEXT NOT NULL DEFAULT 'N'
    CHECK (pending_deactivation IN ('Y','N'))
);

INSERT INTO price_list_new (id, menuref, name, category_id, description,
    image, price, is_active, created_at, created_by, deactivated_at,
    deactivated_by, unit_of_measure, tax_type, tourism_levy_applicable,
    pending_price, proposed_by, proposed_at, decided_by, decided_at,
    pending_deactivation)
SELECT id, menuref, NULL, category_id, description,
    image, price, is_active, created_at, created_by, deactivated_at,
    deactivated_by,
    CASE unit_of_measure
      WHEN 'Piece'   THEN 'PC'
      WHEN 'Service' THEN 'HUR'
      ELSE NULL
    END,
    tax_type, tourism_levy_applicable,
    pending_price, proposed_by, proposed_at, decided_by, decided_at,
    pending_deactivation
FROM price_list;

DROP TABLE price_list;
ALTER TABLE price_list_new RENAME TO price_list;

COMMIT;
PRAGMA foreign_keys = ON;

-- OPTIONAL — John's call: since nearly everything Pumzika sells carries
-- the 2% levy, uncomment the next line (remove the leading --) to set
-- every currently-active item to YES in one go:
-- UPDATE price_list SET tourism_levy_applicable = 'Y' WHERE is_active = 'Y';

-- Sanity check: should report no rows.
PRAGMA foreign_key_check;
