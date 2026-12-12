"""Phase 3 self-test: invoice lifecycle end to end on a throwaway DB."""
import os, sqlite3, tempfile

tmpdir = tempfile.mkdtemp()
db_path = os.path.join(tmpdir, "t.sqlite3")
os.environ["PZ2_DB"] = db_path

SCHEMA = open("schema_for_tests.sql").read() if os.path.exists("schema_for_tests.sql") else None

conn = sqlite3.connect(db_path)
conn.executescript(SCHEMA)
for m in ("migration_phase2.sql", "migration_phase2b.sql"):
    conn.executescript(open(m).read())
conn.executemany("INSERT INTO users (id, name, fullname, email) VALUES (?, ?, ?, ?)",
                 [(1,"John","John","john@example.com"), (3,"Albert","Albert",None),
                  (5,"Ally","Ally",None), (6,"Said","Said",None)])
conn.executemany("INSERT INTO role (id, description) VALUES (?, ?)",
                 [(1,"Sysadmin"),(2,"Director"),(3,"Invoice Clerk"),(4,"Chef")])
conn.executemany("INSERT INTO link_user_role (user_id, role_id) VALUES (?, ?)",
                 [(1,2),(3,2),(5,4),(6,3)])
conn.executescript(open("migration_phase3.sql").read())  # after roles exist, as in the real DB
conn.executescript(open("migration_phase3b.sql").read())
conn.execute("INSERT INTO guest (id, fullname, email, phone, kra_pin) "
             "VALUES (10,'Erika Mustermann','erika@example.de','+49','A001')")
conn.execute("INSERT INTO guest (id, fullname, preferred_currency) "
             "VALUES (11,'Tom Smith','GBP')")

cat_acc = conn.execute("SELECT id FROM category WHERE name='Accommodation'").fetchone()[0]
cat_dis = conn.execute("SELECT id FROM category WHERE name='Courtesy Discount'").fetchone()[0]
conn.execute("INSERT INTO price_list (id, menuref, name, category_id, description, price, "
             "kes_price, currency, tourism_levy_applicable, tax_type, unit_of_measure) "
             f"VALUES (1,'UROOM1','Double room',{cat_acc},'Room night, double',100,13000,'USD','Y','no_vat','NTE')")
conn.execute("INSERT INTO price_list (id, menuref, name, category_id, description, price, "
             "kes_price, currency, tourism_levy_applicable, tax_type, unit_of_measure) "
             f"VALUES (2,'KDISC01','Discount',{cat_dis},'Courtesy discount',500,500,'KES','N','no_vat','C62')")
conn.commit(); conn.close()

from app import app  # noqa: E402
passed = 0
def check(label, cond):
    global passed
    assert cond, f"FAILED: {label}"
    passed += 1
    print(f"  ok — {label}")

def login(c, name):
    c.post("/login", data={"name": name, "password": ""})
    c.post("/set-password", data={"password":"testing-123","password_again":"testing-123"})

c = app.test_client()
print("Said (Invoice Clerk):")
login(c, "Said")
r = c.get("/")
check("Home has New invoice, no CONTINUE yet",
      b"New invoice" in r.data and b"CONTINUE INVOICE" not in r.data)
r = c.get("/invoices/guest-search?q=eri")
check("guest search window finds Erika with a Select button",
      b"Erika Mustermann" in r.data and b"Select" in r.data)
r = c.post("/invoices/start", data={"guest_id": "10"}, follow_redirects=True)
check("selecting Erika starts a KES draft",
      b"Pz Invoice Generation" in r.data and b"A001" in r.data)
conn = sqlite3.connect(db_path); conn.row_factory = sqlite3.Row
inv = conn.execute("SELECT * FROM invoice WHERE status='draft'").fetchone()
conn.close()
check("draft row: KES, rate 1, kra snapshotted",
      inv["currency"]=="KES" and inv["fx_rate"]==1.0 and inv["kra_pin"]=="A001")
iid = inv["id"]
r = c.post(f"/invoices/{iid}/lines", data={"menuref":"uroom1","qty":"2"}, follow_redirects=True)
check("case-insensitive lookup; USD item priced via its KES price on a KES invoice",
      b"Room night, double" in r.data and b"13,000/-" in r.data)
r = c.post(f"/invoices/{iid}/lines", data={"menuref":"KDISC01","qty":"-1"}, follow_redirects=True)
check("negative qty makes a discount line", b"-1" in r.data)
r = c.get(f"/invoices/{iid}")
check("KES totals: net 25,500, levy 520, total 26,020, /- after the number",
      b"25,500/-" in r.data and b"520/-" in r.data and b"26,020/-" in r.data)
r = c.post(f"/invoices/{iid}/currency", data={"currency":"USD"}, follow_redirects=True)
check("currency switch re-quotes lines", b"re-quoted" in r.data)
r = c.get(f"/invoices/{iid}")
check("USD invoice uses the QUOTED $100 (a conversion would give $101)",
      b"$100" in r.data and b"$101" not in r.data)
check("official KES total shown alongside", b"Official KES total" in r.data
      and b"26,020/-" in r.data)
r = c.post(f"/invoices/{iid}/currency", data={"currency":"KES"}, follow_redirects=True)
r = c.post(f"/invoices/{iid}/save", data={"notes":"pay on departure"}, follow_redirects=True)
check("SAVE returns home with CONTINUE (1)", b"CONTINUE INVOICE (1)" in r.data)
r = c.get("/invoices/drafts")
check("drafts list shows the invoice", b"Erika Mustermann" in r.data)
r = c.post(f"/invoices/{iid}/submit", data={"notes":"pay on departure"}, follow_redirects=True)
check("SUBMIT flashes approval outcome", b"submitted for approval" in r.data)
conn = sqlite3.connect(db_path)
row = conn.execute("SELECT status, substr(invoice_document,1,4) AS h, "
                   "total_hospitality_tax FROM invoice WHERE id=?", (iid,)).fetchone()
conn.close()
check("status submitted, PDF stored, levy recorded",
      row[0]=="submitted" and row[1]==b"%PDF" and row[2]==520.0)
r = c.get("/invoices/approvals")
check("clerk blocked from Approvals", r.status_code == 403)

print("GBP conversion (table XchRte fallback):")
r = c.post("/invoices/start", data={"guest_id": "11"}, follow_redirects=True)
conn = sqlite3.connect(db_path); conn.row_factory = sqlite3.Row
inv2 = conn.execute("SELECT * FROM invoice WHERE status='draft'").fetchone(); conn.close()
check("Tom's draft is GBP from the table rate",
      inv2["currency"]=="GBP" and inv2["fx_source"]=="table"
      and abs(inv2["fx_rate"] - 1/171.42) < 1e-9)
c.post(f"/invoices/{inv2['id']}/lines", data={"menuref":"UROOM1","qty":"1"})
r = c.get(f"/invoices/{inv2['id']}")
check("USD item on GBP invoice: 13000 KES -> £76 rounded UP, whole number",
      "£76".encode() in r.data and "£75.8".encode() not in r.data)
r = c.post(f"/invoices/{inv2['id']}/cancel", follow_redirects=True)
conn = sqlite3.connect(db_path)
n = conn.execute("SELECT COUNT(*) FROM invoice WHERE id=?", (inv2["id"],)).fetchone()[0]
nl = conn.execute("SELECT COUNT(*) FROM invoice_lines WHERE invoice_id=?", (inv2["id"],)).fetchone()[0]
conn.close()
check("CANCEL deletes invoice and its lines", n==0 and nl==0)
r = c.get("/guests/10/edit")
check("guest edit screen has an INVOICE button", b">INVOICE<" in r.data)
r = c.post("/invoices/start", data={"guest_id": "10"}, follow_redirects=True)
check("INVOICE button path starts a draft for that guest",
      b"Pz Invoice Generation" in r.data and b"Erika Mustermann" in r.data)
conn = sqlite3.connect(db_path)
conn.execute("DELETE FROM invoice WHERE status='draft'"); conn.commit(); conn.close()
c.get("/logout")

print("Ally (Chef) is shut out:")
login(c, "Ally")
check("no invoice access for Chef", c.get("/invoices/new").status_code == 403)
check("no approvals access for Chef", c.get("/invoices/approvals").status_code == 403)
c.get("/logout")

print("John (Director, fallback approver):")
login(c, "John")
r = c.get("/")
check("Director sees live Approvals", b'href="/invoices/approvals"' in r.data)
r = c.post("/pricelist/1/duplicate", data={"currency":"GBP"}, follow_redirects=True)
check("Duplicate makes the GBP item with CID menuref",
      b"Duplicated as GROOM1 (GBP)" in r.data)
conn = sqlite3.connect(db_path); conn.row_factory = sqlite3.Row
dup = conn.execute("SELECT * FROM price_list WHERE menuref='GROOM1'").fetchone()
conn.close()
check("duplicate: GBP, price ceil(13000/171.42)=76, same KES price",
      dup["currency"]=="GBP" and dup["price"]==76 and dup["kes_price"]==13000)
r = c.post("/pricelist/1/duplicate", data={"currency":"GBP"}, follow_redirects=True)
check("second duplicate into GBP refused", b"already exists" in r.data)
r = c.get("/invoices/approvals")
check("queue shows Erika's invoice with PDF link",
      b"Erika Mustermann" in r.data and b"pro-forma PDF" in r.data)
r = c.get(f"/invoices/{iid}/document")
check("pro-forma PDF served", r.status_code==200 and r.data[:4]==b"%PDF")
r = c.post(f"/invoices/{iid}/approve", data={"number":"abc"}, follow_redirects=True)
check("non-numeric eTIMS number rejected", b"numeric invoice number" in r.data)
r = c.post(f"/invoices/{iid}/approve", data={"number":"7001"}, follow_redirects=True)
check("approval succeeds", b"Invoice 7001 approved" in r.data)
conn = sqlite3.connect(db_path)
row = conn.execute("SELECT status, number, approved_by FROM invoice WHERE id=?", (iid,)).fetchone()
conn.close()
check("status approved, number and approver recorded", row == ("approved", 7001, 1))
r = c.get("/invoices/approvals")
check("queue now empty", b"Nothing waiting" in r.data)

print(f"\nAll {passed} checks passed.")
