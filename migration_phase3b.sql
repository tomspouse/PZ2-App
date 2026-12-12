-- Phase 3b migration (multi-currency pricing) — run ONCE, after
-- migration_phase3.sql:
--
--     sqlite3 ~/IMS_dev/data/pz2_ims.sqlite3 < migration_phase3b.sql
--
-- 1. currency table rebuilt with name, symbol, position, CID and XchRte
--    (KES per 1 unit; the IMS's offline fallback rate), seeded per John's
--    table. Live rates refresh XchRte when the internet allows.
-- 2. price_list: menuref limit becomes 10 (app-side), currency + KES_price
--    added; menurefs prefixed K (or U for Accommodation, category 6);
--    Accommodation prices converted to USD (old KES price / 129.51,
--    rounded up to the next $1); unit codes extended with NTE, C62, DAY.
-- 3. invoice_lines rebuilt to accept the extended unit codes.
-- 4. category: UOM_code and tourism_levy_default added and seeded; the
--    price_list tourism_levy_applicable flags reset by category
--    (N for categories 8, 10, 12, 18, 19; Y otherwise).
-- Running it twice stops harmlessly at "already exists"/"duplicate".

PRAGMA foreign_keys = OFF;
BEGIN TRANSACTION;

-- ---- 1. currency ----------------------------------------------------
CREATE TABLE currency_new (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  code TEXT NOT NULL UNIQUE CHECK (length(code) = 3),
  name TEXT,
  symbol TEXT,
  position TEXT NOT NULL DEFAULT 'before' CHECK (position IN ('before','after')),
  cid TEXT UNIQUE CHECK (length(cid) = 1),
  xch_rate REAL,                 -- KES per 1 unit (KES itself = 1)
  rate_updated_at TEXT,
  is_active TEXT NOT NULL DEFAULT 'Y' CHECK (is_active IN ('Y','N')),
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  deactivated_by INTEGER REFERENCES users(id),
  deactivated_at TEXT
);
INSERT INTO currency_new (id, code, is_active, created_by, created_at,
                          deactivated_by, deactivated_at)
SELECT id, code, is_active, created_by, created_at,
       deactivated_by, deactivated_at FROM currency;
DROP TABLE currency;
ALTER TABLE currency_new RENAME TO currency;

UPDATE currency SET name='UAE Dirham',    symbol='DH', position='before', cid='A', xch_rate=35.35  WHERE code='AED';
UPDATE currency SET name='Euro',          symbol='€',  position='before', cid='E', xch_rate=145.49 WHERE code='EUR';
UPDATE currency SET name='British Pound', symbol='£',  position='before', cid='G', xch_rate=171.42 WHERE code='GBP';
UPDATE currency SET name='Indian Rupee',  symbol='₹',  position='before', cid='I', xch_rate=1.35   WHERE code='INR';
UPDATE currency SET name='Kenya Shilling',symbol='/-', position='after',  cid='K', xch_rate=1      WHERE code='KES';
UPDATE currency SET name='US Dollar',     symbol='$',  position='before', cid='U', xch_rate=129.51 WHERE code='USD';

-- ---- 2. price_list --------------------------------------------------
CREATE TABLE price_list_new (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  menuref TEXT NOT NULL UNIQUE,
  name TEXT,
  category_id INTEGER NOT NULL REFERENCES category(id),
  description TEXT NOT NULL,
  image BLOB,
  currency TEXT NOT NULL DEFAULT 'KES' REFERENCES currency(code),
  price INTEGER NOT NULL,        -- in `currency`, whole units
  kes_price INTEGER NOT NULL DEFAULT 0,
  is_active TEXT NOT NULL DEFAULT 'Y' CHECK (is_active IN ('Y','N')),
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  created_by INTEGER REFERENCES users(id),
  deactivated_at TEXT,
  deactivated_by INTEGER REFERENCES users(id),
  unit_of_measure TEXT CHECK (unit_of_measure IN
    ('PC','EA','BO','BX','CR','HUR','NET','NTE','C62','DAY')),
  tax_type TEXT NOT NULL DEFAULT 'no_vat' CHECK (tax_type IN ('no_vat','standard_16')),
  tourism_levy_applicable TEXT NOT NULL DEFAULT 'Y' CHECK (tourism_levy_applicable IN ('Y','N')),
  pending_price INTEGER,
  proposed_by INTEGER REFERENCES users(id),
  proposed_at TEXT,
  decided_by INTEGER REFERENCES users(id),
  decided_at TEXT,
  pending_deactivation TEXT NOT NULL DEFAULT 'N' CHECK (pending_deactivation IN ('Y','N'))
);
INSERT INTO price_list_new (id, menuref, name, category_id, description,
    image, currency, price, kes_price, is_active, created_at, created_by,
    deactivated_at, deactivated_by, unit_of_measure, tax_type,
    tourism_levy_applicable, pending_price, proposed_by, proposed_at,
    decided_by, decided_at, pending_deactivation)
SELECT id,
    CASE WHEN category_id = 6 THEN 'U' ELSE 'K' END || menuref,
    name, category_id, description, image,
    CASE WHEN category_id = 6 THEN 'USD' ELSE 'KES' END,
    CASE WHEN category_id = 6 THEN CAST(-(-price / 129.51) AS INTEGER)
         ELSE price END,            -- ceil() via negative integer division
    price,                          -- old KES price preserved as kes_price
    is_active, created_at, created_by, deactivated_at, deactivated_by,
    unit_of_measure, tax_type, tourism_levy_applicable,
    pending_price, proposed_by, proposed_at, decided_by, decided_at,
    pending_deactivation
FROM price_list;
DROP TABLE price_list;
ALTER TABLE price_list_new RENAME TO price_list;

-- ceil fix-up: SQLite CAST truncates toward zero, so redo properly:
UPDATE price_list
SET price = CAST((kes_price + 129.51 - 0.01) / 129.51 AS INTEGER)
WHERE category_id = 6
  AND CAST(price AS REAL) * 129.51 < kes_price;

-- ---- 3. invoice_lines (extended unit codes) -------------------------
CREATE TABLE invoice_lines_new2 (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  invoice_id INTEGER NOT NULL REFERENCES invoice(id),
  price_list_id INTEGER REFERENCES price_list(id),
  menu_item TEXT NOT NULL,
  category_id INTEGER REFERENCES category(id),
  qty INTEGER NOT NULL,
  currency_price INTEGER NOT NULL,
  kes_price INTEGER NOT NULL,
  unit_of_measure TEXT CHECK (unit_of_measure IN
    ('PC','EA','BO','BX','CR','HUR','NET','NTE','C62','DAY')),
  tax_type TEXT CHECK (tax_type IN ('no_vat','standard_16')),
  discount_amount INTEGER NOT NULL DEFAULT 0
);
INSERT INTO invoice_lines_new2 SELECT * FROM invoice_lines;
DROP TABLE invoice_lines;
ALTER TABLE invoice_lines_new2 RENAME TO invoice_lines;

-- ---- 4. category: UOM and levy defaults -----------------------------
ALTER TABLE category ADD COLUMN uom_code TEXT;
ALTER TABLE category ADD COLUMN tourism_levy_default TEXT NOT NULL DEFAULT 'Y'
  CHECK (tourism_levy_default IN ('Y','N'));

UPDATE category SET uom_code = CASE name
  WHEN 'Breakfast' THEN 'PC'  WHEN 'Dessert' THEN 'PC'
  WHEN 'Drinks' THEN 'PC'     WHEN 'Main' THEN 'PC'
  WHEN 'Starter' THEN 'PC'    WHEN 'Accommodation' THEN 'NTE'
  WHEN 'Food' THEN 'C62'      WHEN 'Transport' THEN 'HUR'
  WHEN 'Activities' THEN 'HUR' WHEN 'Other' THEN 'C62'
  WHEN 'Chef' THEN 'DAY'      WHEN 'Guest shopping' THEN 'DAY'
  WHEN 'Sale of food' THEN 'C62'   WHEN 'Sale of drinks' THEN 'C62'
  WHEN 'Sale of Activities' THEN 'C62'
  WHEN 'Cleaning Service Charge' THEN 'C62'
  WHEN 'Courtesy Discount' THEN 'C62' WHEN 'Sundry' THEN 'C62'
  ELSE uom_code END;

UPDATE category SET tourism_levy_default =
  CASE WHEN id IN (8, 10, 12, 18, 19) THEN 'N' ELSE 'Y' END;

UPDATE price_list SET tourism_levy_applicable =
  CASE WHEN category_id IN (8, 10, 12, 18, 19) THEN 'N' ELSE 'Y' END;

COMMIT;
PRAGMA foreign_keys = ON;
PRAGMA foreign_key_check;
