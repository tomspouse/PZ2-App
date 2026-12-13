"""
Phase 2 self-test. Builds a throwaway database with John's real schema
(from DB_Schema.pdf), applies the Phase 2 migration, seeds the real users
and roles, then walks the guest and price-list screens as different roles.

Run with:  python3 test_phase2.py
"""

import os
import sqlite3
import tempfile

tmpdir = tempfile.mkdtemp()
db_path = os.path.join(tmpdir, "test.sqlite3")
os.environ["PZ2_DB"] = db_path

SCHEMA = """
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
  phone TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  kra_pin TEXT
);
CREATE TABLE message (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  date TEXT NOT NULL DEFAULT (date('now')),
  guest_id INTEGER REFERENCES guest(id),
  direction TEXT NOT NULL CHECK (direction IN ('IN','OUT')),
  booking_id INTEGER,
  msg_cat_id INTEGER,
  orig_txt TEXT,
  eng_txt TEXT,
  gmail_thread_id TEXT,
  t_notification_id INTEGER,
  source_msg_id TEXT,
  channel TEXT DEFAULT 'email' CHECK (channel IN ('email','chat','manual')),
  raw_source BLOB,
  parse_state TEXT CHECK (parse_state IN ('linked','unresolved','unrecognised'))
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
"""

conn = sqlite3.connect(db_path)
conn.executescript(SCHEMA)
conn.executescript(open("migration_phase2.sql").read())
conn.executescript(open("migration_phase2b.sql").read())
PHASE3_AFTER_ROLES = True
conn.executemany("INSERT INTO users (id, name, fullname) VALUES (?, ?, ?)",
                 [(i, n, n) for i, n in
                  [(1, "John"), (2, "backfill"), (3, "Albert"), (4, "Chengo"),
                   (5, "Ally"), (6, "Said"), (7, "Ben"), (8, "Jay")]])
conn.executemany("INSERT INTO role (id, description) VALUES (?, ?)",
                 [(1, "Sysadmin"), (2, "Director"), (3, "Invoice Clerk"),
                  (4, "Chef"), (5, "Buyer"), (6, "Manager"),
                  (7, "Duty Manager"), (8, "Responder"), (9, "Duty Responder")])
conn.executemany("INSERT INTO link_user_role (user_id, role_id) VALUES (?, ?)",
                 [(1, 2), (3, 2), (4, 5), (5, 4), (6, 3), (7, 6), (8, 7), (8, 6)])
conn.executescript(open("migration_phase3.sql").read())
conn.executescript(open("migration_phase3b.sql").read())
# update_guest_phones.sql added this column on the live master (Oct 2026)
conn.execute("ALTER TABLE guest ADD COLUMN area_code TEXT")
# One existing guest with two invoices, to exercise the Invs window.
conn.execute("""INSERT INTO guest (id, fullname, email, phone)
                VALUES (10, 'Erika Mustermann', 'erika@example.de', '+49 30 123')""")
conn.execute("""INSERT INTO invoice (id, number, guest_id, currency, created_by,
                    invoice_date)
                VALUES (100, 501, 10, 'KES', 6, '2026-08-01')""")
conn.executemany("""INSERT INTO invoice_lines (invoice_id, menu_item, qty,
                        currency_price, kes_price, discount_amount)
                    VALUES (?, ?, ?, ?, ?, ?)""",
                 [(100, "Room night", 2, 6000, 6000, 0),
                  (100, "Dinner", 1, 1500, 1500, 500)])
conn.execute("""INSERT INTO invoice (id, guest_id, currency, created_by,
                    invoice_date)
                VALUES (101, 10, 'KES', 6, '2026-09-01')""")
# One existing price-list item with a legacy 4-char menuref.
conn.execute("""INSERT INTO price_list (id, menuref, category_id, description,
                    price, kes_price, currency, tourism_levy_applicable,
                    unit_of_measure)
                VALUES (50, 'RM01',
                        (SELECT id FROM category WHERE name='Accommodation'),
                        'Room night, double', 6000, 6000, 'KES', 'Y', 'HUR')""")
conn.commit()
conn.close()

import testkit  # noqa: E402  (before the app: no live FX)
from app import app  # noqa: E402
testkit.install(app)

passed = 0

def check(label, cond):
    global passed
    assert cond, f"FAILED: {label}"
    passed += 1
    print(f"  ok — {label}")

def login(client, name):
    testkit.login(client, name)

PNG = (b"\x89PNG\r\n\x1a\n" + b"\x00" * 32)

client = app.test_client()

print("Said (Invoice Clerk) — guests:")
login(client, "Said")
r = client.get("/", follow_redirects=True)
check("Home shows Guests as a live link", b'href="/guests/"' in r.data)
r = client.get("/guests/")
check("guest search lists the backfilled guest", b"Erika Mustermann" in r.data)
r = client.post("/guests/new", data={
    "fullname": "Tom Smith", "phone": "", "email": "tom@example.com",
    "preferred_language": "English"}, follow_redirects=True)
check("missing phone rejected", b"phone number is required" in r.data)
r = client.post("/guests/new", data={
    "fullname": "Tom Smith", "phone": "+44 20 7946", "email": "erika@example.de",
    "preferred_language": "English"}, follow_redirects=True)
check("duplicate email rejected", b"already exists" in r.data)
r = client.post("/guests/new", data={
    "fullname": "Tom Smith", "phone": "+44 20 7946", "email": "tom@example.com",
    "preferred_language": "English", "preferred_currency": "GBP",
    "nationality": "British", "notes": "Prefers the garden room"},
    follow_redirects=True)
check("valid guest saved", b"Tom Smith saved" in r.data)
r = client.get("/guests/?q=tom")
check("search finds by name fragment", b"Tom Smith" in r.data
      and b"Erika" not in r.data)
r = client.get("/guests/?sort=alpha")
check("alphabetical sort puts Erika before Tom",
      r.data.find(b"Erika Mustermann") < r.data.find(b"Tom Smith"))
r = client.get("/guests/")
check("default sort is newest first",
      r.data.find(b"Tom Smith") < r.data.find(b"Erika Mustermann"))
check("sort buttons present", b"Alphabetical" in r.data and b"Newest first" in r.data)
r = client.get("/guests/10/edit")
check("edit screen has Msgs and Invs buttons",
      b"btn-history-msgs" in r.data and b"btn-history-invs" in r.data)
r = client.get("/guests/new")
check("new-guest screen has no history buttons", b"btn-history" not in r.data)
r = client.get("/guests/new")
check("new-guest form defaults both contacts to unknown",
      r.data.count(b'value="unknown"') == 2)
r = client.post("/guests/new", data={
    "fullname": "Airbnb Guest One", "phone": "unknown", "email": "Unknown",
    "preferred_language": "Unknown"}, follow_redirects=True)
check("first unknown-contact guest saved", b"Airbnb Guest One saved" in r.data)
r = client.post("/guests/new", data={
    "fullname": "Airbnb Guest Two", "phone": "unknown", "email": "unknown",
    "preferred_language": "Unknown"}, follow_redirects=True)
check("second unknown-contact guest saved (no duplicate complaint)",
      b"Airbnb Guest Two saved" in r.data)
conn = sqlite3.connect(db_path)
row = conn.execute("SELECT phone, email FROM guest WHERE fullname='Airbnb Guest Two'").fetchone()
g2 = conn.execute("SELECT id FROM guest WHERE fullname='Airbnb Guest Two'").fetchone()[0]
conn.close()
check("unknown stored as NULL in both columns", row == (None, None))
r = client.get(f"/guests/{g2}/edit")
check("edit form shows NULL contacts as unknown",
      r.data.count(b'value="unknown"') == 2)
r = client.get("/guests/10/invoices")
check("Invs window totals the invoice", b"13,000" in r.data)
check("draft invoice shown as (draft)", b"(draft)" in r.data)
r = client.get("/guests/10/messages")
check("Msgs window explains no messages yet", b"No messages recorded" in r.data)
conn = sqlite3.connect(db_path)
conn.execute("INSERT INTO message (guest_id, direction, orig_txt) "
             "VALUES (10, 'IN', 'Hello from Erika | Is breakfast included?')")
conn.commit()
conn.close()
r = client.get("/guests/10/messages")
check("Msgs window lists a stored message",
      b"Hello from Erika" in r.data and b"No messages recorded" not in r.data)
conn = sqlite3.connect(db_path)
tom_id = conn.execute("SELECT id FROM guest WHERE email='tom@example.com'").fetchone()[0]
conn.close()
r = client.get(f"/guests/{tom_id}/notes")
check("Notes window shows the note", b"garden room" in r.data)
r = client.get("/pricelist/")
check("Invoice Clerk blocked from price list", r.status_code == 403)
client.get("/logout")

print("Ally (Chef) — price list:")
login(client, "Ally")
r = client.get("/pricelist/")
check("Chef sees the price list with legacy item", b"RM01" in r.data)
r = client.post("/pricelist/new", data={
    "menuref": "DI", "description": "Dinner, three courses",
    "category_id": "5", "unit_of_measure": "PC", "tax_type": "no_vat",
    "tourism_levy_applicable": "N", "price": "1500"}, follow_redirects=True)
check("too-short menuref rejected", b"3 to 10 characters" in r.data)
r = client.post("/pricelist/new", data={
    "menuref": "TOOLONGREF99", "description": "x", "category_id": "1",
    "unit_of_measure": "PC", "tax_type": "no_vat",
    "tourism_levy_applicable": "N", "price": "1"}, follow_redirects=True)
check("too-long menuref rejected", b"3 to 10 characters" in r.data)
conn = sqlite3.connect(db_path)
cat_food = conn.execute("SELECT id FROM category WHERE name='Sale of food'").fetchone()[0]
conn.close()
r = client.post("/pricelist/new", data={
    "menuref": "DINNER", "name": "Dinner", "description": "Dinner, three courses",
    "category_id": str(cat_food), "unit_of_measure": "PC",
    "tax_type": "no_vat", "tourism_levy_applicable": "N", "price": "1500"},
    follow_redirects=True)
check("valid item saved", b"DINNER saved" in r.data)
r = client.post("/pricelist/new", data={
    "menuref": "BADUNI", "description": "x", "category_id": str(cat_food),
    "unit_of_measure": "Piece", "tax_type": "no_vat",
    "tourism_levy_applicable": "N", "price": "1"}, follow_redirects=True)
check("old unit word now rejected", b"unit of measure from the list" in r.data)
r = client.get("/pricelist/menuref-exists?ref=dinner")
check("live check spots existing ref, case-insensitive", b"true" in r.data)
r = client.post("/pricelist/new", data={
    "menuref": "DINNER", "description": "Another dinner",
    "category_id": str(cat_food), "unit_of_measure": "Piece",
    "tax_type": "no_vat", "tourism_levy_applicable": "N", "price": "1000"},
    follow_redirects=True)
check("duplicate menuref rejected with Already used", b"Already used" in r.data)
r = client.get("/pricelist/50/edit")
check("edit form loads legacy item", b"RM01" in r.data)
r = client.post("/pricelist/50/edit", data={
    "menuref": "RM01", "name": "Double room", "description": "Room night, double",
    "category_id": "1", "unit_of_measure": "", "tax_type": "no_vat",
    "tourism_levy_applicable": "Y", "price": "6500"}, follow_redirects=True)
check("legacy 4-char ref kept unchanged on edit", b"RM01 updated" in r.data)
import sqlite3 as _s
_c = _s.connect(db_path)
_row = _c.execute("SELECT name, unit_of_measure FROM price_list WHERE id=50").fetchone()
_c.close()
check("blank unit allowed on edit", _row[1] is None)
r = client.get("/guests/")
check("Chef blocked from guests", r.status_code == 403)
client.get("/logout")

print("Jay (Manager + Duty Manager) — view only:")
login(client, "Jay")
r = client.get("/pricelist/")
check("Manager can view price list", b"DINNER" in r.data)
check("Manager gets no add-item link", b"Add a new item" not in r.data)
r = client.post("/pricelist/new", data={
    "menuref": "SNEAKY", "description": "x", "category_id": "1",
    "unit_of_measure": "PC", "tax_type": "no_vat",
    "tourism_levy_applicable": "N", "price": "1"})
check("Manager blocked from creating items", r.status_code == 403)
client.get("/logout")

print("Image upload:")
login(client, "John")
conn = sqlite3.connect(db_path)
cat_id = conn.execute("SELECT id FROM category WHERE name='Transport'").fetchone()[0]
conn.close()
import io
r = client.post("/pricelist/new", data={
    "menuref": "TAXI01", "description": "Airport taxi",
    "category_id": str(cat_id), "unit_of_measure": "HUR",
    "tax_type": "no_vat", "tourism_levy_applicable": "N", "price": "3500",
    "image": (io.BytesIO(PNG), "taxi.png")},
    content_type="multipart/form-data", follow_redirects=True)
check("item with image saved", b"TAXI01 saved" in r.data)
conn = sqlite3.connect(db_path)
item_id = conn.execute("SELECT id FROM price_list WHERE menuref='TAXI01'").fetchone()[0]
conn.close()
r = client.get(f"/pricelist/{item_id}/image")
check("image served back as PNG", r.status_code == 200
      and r.mimetype == "image/png")
r = client.get("/pricelist/50/image")
check("item without image 404s", r.status_code == 404)

print("Database state:")
conn = sqlite3.connect(db_path)
row = conn.execute("SELECT preferred_currency, notes FROM guest WHERE email='tom@example.com'").fetchone()
check("migration columns store data", row == ("GBP", "Prefers the garden room"))
n_cat = conn.execute("SELECT COUNT(*) FROM category").fetchone()[0]
check("categories seeded", n_cat == 10)
conn.close()

print(f"\nAll {passed} checks passed.")
