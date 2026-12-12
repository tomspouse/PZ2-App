
CREATE TABLE users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL UNIQUE,
  fullname TEXT NOT NULL,
  email TEXT UNIQUE,
  password_hash TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  created_by INTEGER REFERENCES users(id),
  deactivated_at TEXT,
  deactivated_by INTEGER REFERENCES users(id)
);
CREATE TABLE role (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  description TEXT NOT NULL UNIQUE,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  created_by INTEGER REFERENCES users(id),
  deactivated_at TEXT,
  deactivated_by INTEGER REFERENCES users(id)
);
CREATE TABLE link_user_role (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id),
  role_id INTEGER NOT NULL REFERENCES role(id),
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  created_by INTEGER REFERENCES users(id),
  UNIQUE (user_id, role_id)
);
CREATE TABLE category (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL UNIQUE,
  description TEXT,
  is_active TEXT NOT NULL DEFAULT 'Y' CHECK (is_active IN ('Y','N')),
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  deactivated_by INTEGER REFERENCES users(id),
  deactivated_at TEXT
);
CREATE TABLE currency (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  code TEXT NOT NULL UNIQUE CHECK (length(code) = 3),
  is_active TEXT NOT NULL DEFAULT 'Y' CHECK (is_active IN ('Y','N')),
  created_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  deactivated_by INTEGER REFERENCES users(id),
  deactivated_at TEXT
);
CREATE TABLE guest (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  fullname TEXT NOT NULL,
  email TEXT UNIQUE,
  address TEXT,
  nationality TEXT,
  preferred_language TEXT NOT NULL DEFAULT 'Unknown' CHECK
    (preferred_language IN
     ('English','German','French','Dutch','Swedish','Danish',
      'Norwegian','Spanish','Italian','Arabic','Swahili','Unknown')),
  area_code TEXT,
  phone TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  kra_pin TEXT
);
CREATE TABLE invoice (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  number INTEGER UNIQUE,
  guest_id INTEGER NOT NULL REFERENCES guest(id),
  currency TEXT NOT NULL REFERENCES currency(code),
  created_by INTEGER NOT NULL REFERENCES users(id),
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  approved_by INTEGER REFERENCES users(id),
  approved_at TEXT,
  kra_pin TEXT,
  invoice_date TEXT NOT NULL DEFAULT (date('now')),
  payment_code TEXT CHECK (payment_code IN ('Cash','M-Pesa','Airbnb','Bank','Other')),
  total_vat INTEGER NOT NULL DEFAULT 0,
  total_hospitality_tax INTEGER NOT NULL DEFAULT 0,
  notes TEXT, original_text TEXT
);
CREATE TABLE invoice_lines (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  invoice_id INTEGER NOT NULL REFERENCES invoice(id),
  price_list_id INTEGER REFERENCES price_list(id),
  menu_item TEXT NOT NULL,
  category_id INTEGER REFERENCES category(id),
  qty INTEGER NOT NULL,
  currency_price INTEGER NOT NULL,
  kes_price INTEGER NOT NULL,
  unit_of_measure TEXT CHECK (unit_of_measure IN ('Service','Piece','NIU')),
  tax_type TEXT CHECK (tax_type IN ('no_vat','standard_16')),
  discount_amount INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE price_list (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  menuref TEXT NOT NULL UNIQUE,
  category_id INTEGER NOT NULL REFERENCES category(id),
  description TEXT NOT NULL,
  image BLOB,
  price INTEGER NOT NULL,
  is_active TEXT NOT NULL DEFAULT 'Y' CHECK (is_active IN ('Y','N')),
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  created_by INTEGER REFERENCES users(id),
  deactivated_at TEXT,
  deactivated_by INTEGER REFERENCES users(id),
  unit_of_measure TEXT CHECK (unit_of_measure IN ('Service','Piece','NIU')),
  tax_type TEXT NOT NULL DEFAULT 'no_vat' CHECK (tax_type IN ('no_vat','standard_16')),
  tourism_levy_applicable TEXT NOT NULL DEFAULT 'N' CHECK (tourism_levy_applicable IN ('Y','N')),
  pending_price INTEGER,
  proposed_by INTEGER REFERENCES users(id),
  proposed_at TEXT,
  decided_by INTEGER REFERENCES users(id),
  decided_at TEXT,
  pending_deactivation TEXT NOT NULL DEFAULT 'N' CHECK (pending_deactivation IN ('Y','N'))
);

-- Home Screen to-do list (migration_phase4_todo.sql)
CREATE TABLE todo (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  title       TEXT NOT NULL CHECK (length(trim(title)) > 0),
  priority    TEXT NOT NULL DEFAULT 'Normal'
                CHECK (priority IN ('High','Normal','Low')),
  assigned_to INTEGER REFERENCES users(id),
  due_date    TEXT,
  created_by  INTEGER NOT NULL REFERENCES users(id),
  created_at  TEXT NOT NULL DEFAULT (datetime('now')),
  done_at     TEXT,
  done_by     INTEGER REFERENCES users(id)
);
