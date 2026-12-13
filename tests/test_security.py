"""Security self-test: CSRF, first login, login throttle, access checks,
self-approval and stable invoice totals, on a throwaway DB. Offline."""
import os
import re
import sqlite3
import tempfile

tmpdir = tempfile.mkdtemp()
db_path = os.path.join(tmpdir, "t.sqlite3")
os.environ["PZ2_DB"] = db_path
os.environ["PZ2_SECRET_KEY"] = "test-secret-from-env"

conn = sqlite3.connect(db_path)
conn.executescript(open("schema_for_tests.sql").read())
for m in ("migration_phase2.sql", "migration_phase2b.sql"):
    conn.executescript(open(m).read())
conn.executemany("INSERT INTO users (id, name, fullname, email) VALUES (?, ?, ?, ?)",
                 [(1, "John", "John", None), (3, "Albert", "Albert", None),
                  (6, "Said", "Said", None), (7, "Ben", "Ben", None),
                  (8, "Newbie", "Newbie", None)])
conn.executemany("INSERT INTO role (id, description) VALUES (?, ?)",
                 [(1, "Sysadmin"), (2, "Director"), (3, "Invoice Clerk")])
conn.executemany("INSERT INTO link_user_role (user_id, role_id) VALUES (?, ?)",
                 [(1, 2), (3, 2), (6, 3), (7, 3), (8, 3)])
conn.executescript(open("migration_phase3.sql").read())
conn.executescript(open("migration_phase3b.sql").read())
conn.executescript(open("migration_phase4_todo.sql").read())
conn.execute("INSERT INTO guest (id, fullname) VALUES (10, 'Erika Mustermann')")
cat = conn.execute("SELECT id FROM category WHERE name='Accommodation'").fetchone()[0]
conn.execute("INSERT INTO price_list (id, menuref, name, category_id, description, price, "
             "kes_price, currency, tourism_levy_applicable, tax_type, unit_of_measure) "
             f"VALUES (1,'KROOM1','Double room',{cat},'Room night, double',"
             "13000,13000,'KES','Y','no_vat','NTE')")
conn.commit()
conn.close()

import testkit  # noqa: E402  (before the app: no live FX)
from app import app  # noqa: E402
import manage  # noqa: E402
import security  # noqa: E402
testkit.install(app)

passed = 0


def check(label, cond):
    global passed
    assert cond, f"FAILED: {label}"
    passed += 1
    print(f"  ok — {label}")


def q(sql, *args):
    c = sqlite3.connect(db_path)
    try:
        return c.execute(sql, args).fetchone()
    finally:
        c.close()


def body(r):
    return r.get_data(as_text=True)


print("Serving configuration:")
check("secret key comes from PZ2_SECRET_KEY", app.secret_key == "test-secret-from-env")
check("session cookie is HttpOnly and SameSite=Lax",
      app.config["SESSION_COOKIE_HTTPONLY"] and app.config["SESSION_COOKIE_SAMESITE"] == "Lax")
src = open("app.py").read()
check("dev server binds PZ2_HOST, default 127.0.0.1 (not 0.0.0.0)",
      'os.environ.get("PZ2_HOST", "127.0.0.1")' in src and '"0.0.0.0"' not in src)

print("CSRF:")
anon = app.test_client()
post_rules = [r for r in app.url_map.iter_rules()
              if "POST" in r.methods and not r.rule.startswith("/static")]
check("the app has POST routes to protect", len(post_rules) >= 15)
john = app.test_client()
testkit.login(john, "John")
for rule in post_rules:
    url = re.sub(r"<int:\w+>", "1", rule.rule)
    url = re.sub(r"<(?:\w+:)?\w+>", "x", url)
    r = john.post(url, data={}, csrf=False)
    check(f"POST {url} without a token is refused", r.status_code == 400)
r = john.post("/todo/add", data={"title": "forged"}, csrf="not-the-token")
check("a wrong token is refused", r.status_code == 400)
check("nothing was written by the forged posts",
      q("SELECT COUNT(*) FROM todo WHERE title='forged'")[0] == 0)
r = john.post("/todo/add", data={"title": "genuine"})
check("the real token is accepted", r.status_code == 302
      and q("SELECT COUNT(*) FROM todo WHERE title='genuine'")[0] == 1)
r = john.get("/")
check("pages carry the hidden token field", 'name="csrf_token"' in body(r))

print("Creating an invoice needs a POST:")
before = q("SELECT COUNT(*) FROM invoice")[0]
r = john.get("/invoices/from-guest/10")
check("opening the after-new-guest link creates no invoice",
      r.status_code == 200 and q("SELECT COUNT(*) FROM invoice")[0] == before)
check("it offers a Start invoice button instead", "Start invoice" in body(r))

print("First login:")
c = app.test_client()
for pw in ("", "anything-at-all"):
    r = c.post("/login", data={"name": "Newbie", "password": pw}, follow_redirects=True)
    check(f"a user with no password can't get in, and isn't told why (password {pw!r})",
          "Name or password not recognised" in body(r) and "Sign out" not in body(r))
check("and no password was set for them",
      q("SELECT password_hash FROM users WHERE name='Newbie'")[0] is None)
check("/set-password no longer works signed out",
      c.post("/set-password", data={"password": "x" * 10, "password_again": "x" * 10}
             ).status_code == 302
      and q("SELECT password_hash FROM users WHERE name='Newbie'")[0] is None)
manage.set_password("Newbie", "first-pass-1", db_path)
r = testkit.login(c, "Newbie", "first-pass-1")
check("manage.py set-password lets them in", "Sign out" in body(r))
r = c.post("/set-password", data={"current_password": "wrong", "password": "new-pass-22",
                                  "password_again": "new-pass-22"}, follow_redirects=True)
check("changing password needs the current one", "current password is not right" in body(r))
r = c.post("/set-password", data={"current_password": "first-pass-1",
                                  "password": "new-pass-22",
                                  "password_again": "new-pass-22"}, follow_redirects=True)
check("with it, the password changes", "Password changed" in body(r))
try:
    manage.set_password("Newbie", "short", db_path)
    short_ok = True
except ValueError:
    short_ok = False
check("manage.py refuses a short password", not short_ok)

print("Login throttle:")
security.login_throttle.reset()
testkit.give_password(db_path, "Said")
t = app.test_client()
r = t.post("/login", data={"name": "Nobody", "password": "x"}, follow_redirects=True)
check("an unknown name gets the same message as a wrong password",
      "Name or password not recognised" in body(r))
security.login_throttle.reset()
for name in ("Said", "Said", "Said", " said ", "SAID "):
    t.post("/login", data={"name": name, "password": "wrong"})
r = t.post("/login", data={"name": "Said", "password": testkit.TEST_PASSWORD})
check("after 5 failures (spacing and case varied) even the right password is held off",
      r.status_code == 429 and "Too many failed attempts" in body(r))
security.login_throttle.reset()
r = t.post("/login", data={"name": "Said", "password": testkit.TEST_PASSWORD})
check("once the window passes, the right password works", r.status_code == 302)
clock = [0.0]
th = security.LoginThrottle(clock=lambda: clock[0])
for _ in range(5):
    th.record_failure("x", "1.2.3.4")
check("throttle locks at 5 failures", th.is_locked("x", "1.2.3.4"))
check("throttle is per address", not th.is_locked("x", "5.6.7.8"))
clock[0] += security.THROTTLE_WINDOW_SECONDS + 1
check("throttle releases after the window", not th.is_locked("x", "1.2.3.4"))
for i in range(50):
    th.record_failure(f"made-up-{i}", "9.9.9.9")
clock[0] += security.THROTTLE_WINDOW_SECONDS + 1
th.record_failure("one-more", "9.9.9.9")
check("names never tried again are forgotten after the window (no memory growth)",
      len(th) == 1)

print("Demo seed safety:")
import seed_demo  # noqa: E402
src_seed = open("seed_demo.py").read()
check("seed_demo ignores PZ2_DB and takes no other target",
      'os.environ.get("PZ2_DB"' not in src_seed and "--db" not in src_seed)
check("seed_demo only ever writes data/pz2_demo.sqlite3",
      seed_demo.DEFAULT_DB.endswith(os.path.join("data", "pz2_demo.sqlite3")))
# Every argument shape main() can get: (args, expected exit, outputs touched?)
_saved = (seed_demo.DEFAULT_DB, seed_demo.CREDENTIALS)
seed_demo.DEFAULT_DB = os.path.join(tmpdir, "seed", "pz2_demo.sqlite3")
seed_demo.CREDENTIALS = os.path.join(tmpdir, "seed", "demo_credentials.txt")
os.makedirs(os.path.dirname(seed_demo.DEFAULT_DB), exist_ok=True)
def _mtime(p):
    return os.path.getmtime(p) if os.path.exists(p) else None
for args, want, label in [
    (["seed_demo.py"], 0, "no DB yet: builds it"),
    (["seed_demo.py"], 1, "DB exists, no --force: refuses"),
    (["seed_demo.py", "--db", "/x.sqlite3", "--force"], 2, "removed --db option: refused"),
    (["seed_demo.py", "--forse"], 2, "typo: refused"),
    (["seed_demo.py", "--force"], 0, "--force: rebuilds"),
]:
    before = (_mtime(seed_demo.DEFAULT_DB), _mtime(seed_demo.CREDENTIALS))
    got = seed_demo.main(args)
    after = (_mtime(seed_demo.DEFAULT_DB), _mtime(seed_demo.CREDENTIALS))
    untouched = before == after
    check(f"seed_demo {label} (exit {want})",
          got == want and (untouched if want != 0 else True))
seed_demo.DEFAULT_DB, seed_demo.CREDENTIALS = _saved
demo_path = os.path.join(tmpdir, "demo.sqlite3")
pw = seed_demo.build(demo_path)
check("the demo build itself works (one login per role)",
      set(pw) == {u[0] for u in seed_demo.USERS}
      and sqlite3.connect(demo_path).execute("SELECT COUNT(*) FROM bookings").fetchone()[0] == 8)

print("Invoice PDFs, approvals and totals:")
said = t  # signed in as Said above
r = said.post("/invoices/start", data={"guest_id": "10"})
inv = q("SELECT id FROM invoice WHERE status='draft' AND created_by=6")[0]
said.post(f"/invoices/{inv}/lines", data={"menuref": "KROOM1", "qty": "1"})
said.post(f"/invoices/{inv}/submit", data={"notes": ""})
check("Said's invoice is submitted with levy stored",
      q("SELECT status, total_hospitality_tax FROM invoice WHERE id=?", inv) == ("submitted", 260.0))
check("Said can open their own PDF", said.get(f"/invoices/{inv}/document").status_code == 200)
ben = app.test_client()
testkit.login(ben, "Ben")
check("another clerk can't open it", ben.get(f"/invoices/{inv}/document").status_code == 403)
check("a Director can", john.get(f"/invoices/{inv}/document").status_code == 200)

r = john.get("/guests/10/invoices")
check("guest list shows the full total, levy included", "13,260.00" in body(r))
c2 = sqlite3.connect(db_path)
c2.execute("UPDATE price_list SET tourism_levy_applicable='N' WHERE id=1")
c2.commit()
c2.close()
r = john.get("/guests/10/invoices")
check("a later price-list levy change leaves the submitted total alone",
      "13,260.00" in body(r))

r = john.post("/invoices/start", data={"guest_id": "10"})
own = q("SELECT id FROM invoice WHERE status='draft' AND created_by=1")[0]
john.post(f"/invoices/{own}/lines", data={"menuref": "KROOM1", "qty": "1"})
john.post(f"/invoices/{own}/submit", data={"notes": ""})
r = john.post(f"/invoices/{own}/approve", data={"number": "9001"}, follow_redirects=True)
check("a Director can't approve an invoice they raised",
      "someone else must approve it" in body(r)
      and q("SELECT status FROM invoice WHERE id=?", own)[0] == "submitted")
albert = app.test_client()
testkit.login(albert, "Albert")
albert.post(f"/invoices/{own}/approve", data={"number": "9001"})
check("another Director can",
      q("SELECT status, approved_by FROM invoice WHERE id=?", own) == ("approved", 3))

print(f"\nAll {passed} checks passed.")
