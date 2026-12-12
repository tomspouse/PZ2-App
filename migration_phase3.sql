-- Phase 3 migration — run ONCE, after the phase-2 migrations:
--
--     sqlite3 ~/IMS_dev/data/pz2_ims.sqlite3 < migration_phase3.sql
--
-- What it does:
--   1. Adds the Duty Director role (assign it to the current duty holder
--      in User admin/SQL; there should only ever be one at a time).
--   2. invoice.invoice_document (the pro-forma PDF, later replaced by the
--      official eTIMS PDF), invoice.status (draft/submitted/approved —
--      all historic rows become 'approved'), submission audit columns,
--      and the exchange rate used at generation time.
--   3. currency.last_rate / rate_updated_at — the cached KES->currency
--      rate, refreshed automatically when the app can reach the
--      internet, used as fallback when it can't. You can also set
--      last_rate by hand for a manual fallback rate.
-- Running it twice stops harmlessly at a "duplicate column" error.

PRAGMA foreign_keys = ON;

INSERT OR IGNORE INTO role (description) VALUES ('Duty Director');

ALTER TABLE invoice ADD COLUMN invoice_document BLOB;
ALTER TABLE invoice ADD COLUMN status TEXT NOT NULL DEFAULT 'approved'
  CHECK (status IN ('draft','submitted','approved'));
ALTER TABLE invoice ADD COLUMN submitted_at TEXT;
ALTER TABLE invoice ADD COLUMN fx_rate REAL;      -- units of invoice currency per 1 KES
ALTER TABLE invoice ADD COLUMN fx_source TEXT;    -- 'live', 'cached' or 'manual'

ALTER TABLE currency ADD COLUMN last_rate REAL;   -- units per 1 KES
ALTER TABLE currency ADD COLUMN rate_updated_at TEXT;

-- ---------------------------------------------------------------------
-- Rebuild invoice_lines (deferred from revision B): its unit_of_measure
-- CHECK still held the old Piece/Service/NIU list, which would reject
-- every new line copied from the migrated price list. Historic values
-- are converted with the same mapping as revision B. All rows, ids and
-- links are preserved.
PRAGMA foreign_keys = OFF;
BEGIN TRANSACTION;

CREATE TABLE invoice_lines_new (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  invoice_id INTEGER NOT NULL REFERENCES invoice(id),
  price_list_id INTEGER REFERENCES price_list(id),
  menu_item TEXT NOT NULL,
  category_id INTEGER REFERENCES category(id),
  qty INTEGER NOT NULL,
  currency_price INTEGER NOT NULL,
  kes_price INTEGER NOT NULL,
  unit_of_measure TEXT CHECK
    (unit_of_measure IN ('PC','EA','BO','BX','CR','HUR','NET')),
  tax_type TEXT CHECK (tax_type IN ('no_vat','standard_16')),
  discount_amount INTEGER NOT NULL DEFAULT 0
);

INSERT INTO invoice_lines_new (id, invoice_id, price_list_id, menu_item,
    category_id, qty, currency_price, kes_price, unit_of_measure,
    tax_type, discount_amount)
SELECT id, invoice_id, price_list_id, menu_item, category_id, qty,
    currency_price, kes_price,
    CASE unit_of_measure
      WHEN 'Piece'   THEN 'PC'
      WHEN 'Service' THEN 'HUR'
      WHEN 'NIU'     THEN NULL
      ELSE unit_of_measure
    END,
    tax_type, discount_amount
FROM invoice_lines;

DROP TABLE invoice_lines;
ALTER TABLE invoice_lines_new RENAME TO invoice_lines;

COMMIT;
PRAGMA foreign_keys = ON;
PRAGMA foreign_key_check;
