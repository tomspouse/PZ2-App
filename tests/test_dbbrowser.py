"""Database Browser self-test (TASK_db_browser.md) on a throwaway DB.

Covers: role gate, the four /db screens, bad names 404, password_hash never
shown, writes refused (and impossible: read-only connection), the
English->SQL tab with a stand-in `claude` script (never the real CLI), and
the Home Screen task list. Run:  python3 test_dbbrowser.py
"""
import hashlib, html, json, os, re, sqlite3, stat, sys, tempfile

tmpdir = tempfile.mkdtemp()
db_path = os.path.join(tmpdir, "t.sqlite3")
os.environ["PZ2_DB"] = db_path

conn = sqlite3.connect(db_path)
conn.executescript(open("schema_for_tests.sql").read())
for m in ("migration_phase2.sql", "migration_phase2b.sql"):
    conn.executescript(open(m).read())
conn.executemany("INSERT INTO users (id, name, fullname, email) VALUES (?, ?, ?, ?)",
                 [(1, "John", "John", "john@example.com"), (5, "Ally", "Ally", None),
                  (6, "Said", "Said", None), (9, "Sys", "Sys Admin", None)])
conn.executemany("INSERT INTO role (id, description) VALUES (?, ?)",
                 [(1, "Sysadmin"), (2, "Director"), (3, "Invoice Clerk"), (4, "Chef")])
conn.executemany("INSERT INTO link_user_role (user_id, role_id) VALUES (?, ?)",
                 [(1, 2), (5, 4), (6, 3), (9, 1)])
conn.executescript(open("migration_phase3.sql").read())
conn.executescript(open("migration_phase3b.sql").read())

# The RMS tables live in the real DB but not in schema_for_tests.sql;
# minimal copies of their real shape, enough for the browser and reports.
conn.executescript("""
CREATE TABLE IF NOT EXISTS t_notifications (id INTEGER PRIMARY KEY,
  notification_type TEXT NOT NULL UNIQUE, example_subject TEXT, current_msg_cat TEXT);
CREATE TABLE IF NOT EXISTS msg_cat (id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL UNIQUE, description TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS bookings (id INTEGER PRIMARY KEY AUTOINCREMENT,
  guest_id INTEGER REFERENCES guest(id), booking_date TEXT, num_coming INTEGER,
  check_in TEXT, check_out TEXT, suite TEXT, airbnb_booking_ref TEXT,
  guest_paid INTEGER, earnings TEXT, host_payout INTEGER, date_pmt_sent TEXT,
  currency_id INTEGER REFERENCES currency(id), confirmation_code TEXT, date_pmt_rx TEXT);
CREATE TABLE IF NOT EXISTS message (id INTEGER PRIMARY KEY AUTOINCREMENT,
  date TEXT NOT NULL DEFAULT (date('now')), guest_id INTEGER REFERENCES guest(id),
  direction TEXT NOT NULL CHECK (direction IN ('IN','OUT')),
  booking_id INTEGER REFERENCES bookings(id), msg_cat_id INTEGER REFERENCES msg_cat(id),
  orig_txt TEXT, eng_txt TEXT, gmail_thread_id TEXT,
  t_notification_id INTEGER REFERENCES t_notifications(id));
""")
conn.executemany("INSERT INTO t_notifications (id, notification_type) VALUES (?, ?)",
                 [(1, "Guest message in a booking thread"), (11, "Cancellation")])
conn.execute("INSERT INTO msg_cat (id, name, description) VALUES (1, 'Action required', 'x')")
conn.execute("INSERT INTO guest (id, fullname, email) VALUES (10, 'Erika Mustermann', 'erika@example.de')")
conn.execute("INSERT INTO guest (id, fullname) VALUES (11, 'Tom Smith')")
conn.executemany(
    "INSERT INTO bookings (id, guest_id, check_in, check_out, suite, num_coming, "
    "confirmation_code, guest_paid, host_payout) VALUES (?,?,date('now',?),date('now',?),?,?,?,?,?)",
    [(1, 10, "+2 days", "+5 days", "Ndovu", 2, "HMKEEP0001", 400, 340),
     (2, 11, "+3 days", "+4 days", "Klipspringer", 1, "HMGONE0002", 100, 85),
     (3, 10, "-90 days", "-85 days", "Ndovu", 2, "HMPAST0003", 500, 425)])
LONG = "RE: Reservation for Pumzika-tu | " + "Habari! " * 40 + "THE-VERY-END"
conn.execute("INSERT INTO message (guest_id, direction, booking_id, msg_cat_id, orig_txt, "
             "t_notification_id) VALUES (10, 'IN', 1, 1, ?, 1)", (LONG,))
conn.execute("INSERT INTO message (direction, orig_txt, t_notification_id) VALUES "
             "('IN', 'Canceled: Reservation HMGONE0002 for Dec 1 – 2', 11)")
conn.executemany("INSERT INTO message (guest_id, direction, orig_txt) VALUES (11, 'OUT', ?)",
                 [(f"Reply number {i} 100%_done",) for i in range(58)])   # 60 messages total
conn.executescript(open("migration_phase4_todo.sql").read())
conn.commit(); conn.close()

import testkit  # noqa: E402  (before the app: no live FX)
import app as app_module  # noqa: E402
import dbbrowser, nl2sql  # noqa: E402
app = app_module.app
testkit.install(app)

passed = 0
def check(label, cond):
    global passed
    assert cond, f"FAILED: {label}"
    passed += 1
    print(f"  ok — {label}")

def login(c, name):
    testkit.login(c, name)

def text(r):
    return html.unescape(r.get_data(as_text=True))

def md5():
    return hashlib.md5(open(db_path, "rb").read()).hexdigest()

# Everyone logs in first (that writes their password hashes), so the DB
# fingerprint taken afterwards must survive every /db request untouched.
clients = {}
for name in ("John", "Ally", "Said", "Sys"):
    clients[name] = app.test_client()
    login(clients[name], name)
john, ally, said, sys_ = (clients[n] for n in ("John", "Ally", "Said", "Sys"))
hashes = [r[0] for r in sqlite3.connect(db_path).execute(
    "SELECT password_hash FROM users WHERE password_hash IS NOT NULL")]
assert len(hashes) == 4
def no_hash_value(t):
    return not any(h in t or h[:20] in t for h in hashes)
def no_hash(t):
    return "password_hash" not in t and no_hash_value(t)

before = md5()

print("Role gate:")
for path in ("/db/", "/db/table/guest", "/db/table/guest/10", "/db/query",
             "/db/query.csv?q=future_bookings", "/db/sql"):
    check(f"Chef gets 403 on {path}", ally.get(path).status_code == 403)
check("Invoice Clerk gets 403 on /db/", said.get("/db/").status_code == 403)
check("Clerk can't POST free SQL either",
      said.post("/db/sql", data={"sql": "SELECT 1"}).status_code == 403)
check("Director sees the Database menu item", 'href="/db/"' in text(john.get("/")))
check("Clerk has no Database menu item", 'href="/db/"' not in text(said.get("/")))
check("Sysadmin may browse", sys_.get("/db/").status_code == 200
      and sys_.get("/db/table/guest").status_code == 200)
check("Free SQL is Directors only (Sysadmin 403)", sys_.get("/db/sql").status_code == 403)
check("Free SQL link hidden from Sysadmin", "Free SQL" not in text(sys_.get("/db/")))
check("signed-out visitor is sent to login",
      app.test_client().get("/db/").status_code == 302)

print("Screen 1 — tables overview:")
t = text(john.get("/db/"))
check("overview lists groups and tables",
      all(s in t for s in ("IMS", "RMS", "Security", "/db/table/guest", "/db/table/message")))
check("overview shows Free SQL link to Director", "Free SQL" in t)
check("no password_hash on overview", no_hash(t))

print("Screen 2 — browse a table:")
t = text(john.get("/db/table/guest"))
check("table page renders with rows", "Erika Mustermann" in t and "Tom Smith" in t)
check("unknown table 404s", john.get("/db/table/nosuch").status_code == 404)
check("sqlite internals 404", john.get("/db/table/sqlite_master").status_code == 404)
check("SQL in a table name 404s",
      john.get('/db/table/guest%22;%20DROP%20TABLE%20guest;--').status_code == 404)
check("missing row 404s", john.get("/db/table/guest/99999").status_code == 404)
check("bogus sort column ignored",
      john.get("/db/table/guest?sort=fullname;DROP").status_code == 200)
t = text(john.get("/db/table/message"))
check("50 rows per page", t.count('href="/db/table/message/') == 50 and "Page 1 of 2" in t)
check("page 2 has the other 10",
      text(john.get("/db/table/message?page=2")).count('href="/db/table/message/') == 10)
check("long text cut in the grid", "…" in t and "THE-VERY-END" not in t)
t = text(john.get("/db/table/message/1"))
check("row detail shows the full text", "THE-VERY-END" in t)
check("row detail links foreign keys", "/db/table/guest/10" in t and "/db/table/bookings/1" in t)
t = text(john.get("/db/table/message?fcol=orig_txt&q=100%25_done&sort=id&dir=desc"))
check("filter treats % and _ literally", "Rows 1–50 of 58" in t)
check("filter on a missing word finds nothing",
      "No rows" in text(john.get("/db/table/guest?fcol=fullname&q=zzzz")))
for path in ("/db/table/users", "/db/table/users/1",
             "/db/table/users?sort=password_hash",
             "/db/table/users?fcol=password_hash&q=" + hashes[0][:12]):
    t = text(john.get(path))
    check(f"password_hash never shown: {path[:40]}", no_hash(t))
check("users page still lists users", "John" in text(john.get("/db/table/users")))

print("Screen 3 — saved reports:")
for key in dbbrowser.QUERIES:
    check(f"report '{key}' renders", john.get(f"/db/query?q={key}").status_code == 200)
check("unknown report 404s", john.get("/db/query?q=drop_everything").status_code == 404)
t = text(john.get("/db/query?q=future_bookings"))
check("future bookings: kept, cancelled and past left out",
      "HMKEEP0001" in t and "HMGONE0002" not in t and "HMPAST0003" not in t)
check("guest history asks for a guest first",
      "Pick a guest" in text(john.get("/db/query?q=guest_history")))
t = text(john.get("/db/query?q=guest_history&guest_id=11"))
check("guest history marks the cancelled booking", "CANCELLED" in t and "Tom Smith" in t)
r = john.get("/db/query.csv?q=guest_history&guest_id=10")
body = r.get_data(as_text=True)
check("CSV download", r.status_code == 200 and r.mimetype == "text/csv"
      and "attachment" in r.headers["Content-Disposition"] and body.startswith("﻿"))
check("CSV has the full, uncut text", "THE-VERY-END" in body)
check("CSV for guest history without a guest 404s",
      john.get("/db/query.csv?q=guest_history").status_code == 404)

print("Screen 4 — free SQL:")
def run(sql, **extra):
    return text(john.post("/db/sql", data={"action": "run", "sql": sql, **extra}))
check("a SELECT runs", "1 row" in run("SELECT COUNT(*) AS n FROM guest"))
check("a ';' inside quotes is fine", "1 row" in run("SELECT 'a;b' AS x"))
for bad in ("DELETE FROM guest", "UPDATE guest SET fullname='x'", "DROP TABLE guest",
            "INSERT INTO todo (title, created_by) VALUES ('x', 1)", "PRAGMA table_info(users)",
            "ATTACH 'x.db' AS x"):
    check(f"refused: {bad[:30]}", "Only SELECT" in run(bad))
check("second statement refused", "one statement" in run("SELECT 1; DELETE FROM guest"))
check("write hidden inside WITH refused",
      "can only read" in run("WITH d AS (SELECT 1) DELETE FROM guest"))
check("pragma functions refused", "can only read" in run("SELECT * FROM pragma_table_info('users')"))
for q in ("SELECT password_hash FROM users", "SELECT * FROM users",
          "SELECT name FROM users WHERE password_hash LIKE '%a%'"):
    t = run(q)   # the typed SQL is echoed in the editor, so test hash VALUES
    check(f"password column blocked: {q[:35]}", "Password hashes" in t and no_hash_value(t))
check("users without the hash is fine", "4 rows" in run("SELECT id, name FROM users"))
t = run("WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i+1 FROM n) SELECT i FROM n")
check("results capped at 1,000 rows", "stopped at 1,000" in t)
dbbrowser.SQL_SECONDS = 1
t = run("WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i+1 FROM n) SELECT count(*) FROM n")
check("runaway query stopped by the time limit", "took longer than" in t)
dbbrowser.SQL_SECONDS = 5
check("SQLite error text shown", "no such table: nosuch" in run("SELECT * FROM nosuch"))
r = john.post("/db/sql", data={"action": "run", "sql": "SELECT id, fullname FROM guest", "csv": "1"})
check("free SQL CSV download", r.mimetype == "text/csv" and "Erika Mustermann" in r.get_data(as_text=True))
# The real safety net: even with the polite check skipped, the read-only
# connection and authorizer make a write impossible.
try:
    dbbrowser.run_free_sql("DELETE FROM guest")
    wrote = True
except sqlite3.Error:
    wrote = False
check("write impossible even bypassing the SELECT check", not wrote)
with app.test_request_context():
    try:
        dbbrowser.get_ro_db().execute("DELETE FROM guest")
        ro_wrote = True
    except sqlite3.OperationalError as exc:
        ro_wrote = "readonly" not in str(exc)
check("the browser's own connection is read-only", not ro_wrote)

print("English -> SQL (stand-in claude, never the real one):")
fake = os.path.join(tmpdir, "claude")
log = os.path.join(tmpdir, "fake_cli.json")
mode = os.path.join(tmpdir, "fake_mode")
with open(fake, "w") as f:
    f.write(f'''#!{sys.executable}
import json, os, sys
stdin = sys.stdin.read()
json.dump({{"argv": sys.argv[1:], "stdin": stdin, "cwd_files": os.listdir("."),
           "has_key": "ANTHROPIC_API_KEY" in os.environ}}, open({log!r}, "w"))
m = open({mode!r}).read().strip()
if m == "ok":
    print(json.dumps({{"is_error": False, "result": "EXPLANATION: Guests by name.\\nSQL:\\n```sql\\nSELECT fullname FROM guest ORDER BY fullname\\n```"}}))
elif m == "delete":
    print(json.dumps({{"is_error": False, "result": "EXPLANATION: x\\nSQL:\\nDELETE FROM guest"}}))
elif m == "none":
    print(json.dumps({{"is_error": False, "result": "EXPLANATION: No weather data here.\\nSQL:\\nNONE"}}))
elif m == "login":
    print(json.dumps({{"is_error": True, "result": "Not logged in · Please run /login"}})); sys.exit(1)
''')
os.chmod(fake, os.stat(fake).st_mode | stat.S_IEXEC)

real_find = nl2sql.find_cli
nl2sql.find_cli = lambda: None
t = text(john.get("/db/sql?tab=english"))
check("not installed: says so and button disabled",
      "isn't installed" in t
      and re.search(r"<button[^>]*\bdisabled\b[^>]*>Write the SQL", t))
check("typed SQL still works without the CLI", "1 row" in run("SELECT 1"))

nl2sql.find_cli = lambda: fake
os.environ["ANTHROPIC_API_KEY"] = "must-not-reach-the-cli"
def ask(m, q="List the guests by name"):
    open(mode, "w").write(m)
    return text(john.post("/db/sql", data={"action": "translate", "question": q}))
t = ask("ok")
calls = json.load(open(log))
check("generated SQL lands in the editor", "SELECT fullname FROM guest ORDER BY fullname" in t)
check("…with the explanation", "Guests by name." in t)
check("…and is NOT run until Run is pressed", "db-count" not in t)
a = calls["argv"]
check("CLI runs one-shot, JSON, tools and connectors off",
      a[0] == "-p" and a[a.index("--output-format") + 1] == "json"
      and a[a.index("--tools") + 1] == "" and "--strict-mcp-config" in a
      and "--no-session-persistence" in a)
sp = a[a.index("--system-prompt") + 1]
check("Claude gets the structure, never password_hash or guest data",
      "CREATE TABLE guest" in sp and "password_hash" not in sp.split("Database schema:")[1]
      and "Erika" not in sp)
check("question goes on stdin, not the command line",
      "List the guests by name" in calls["stdin"] and not any("List the guests" in x for x in a))
check("CLI runs in an empty folder without the API key",
      calls["cwd_files"] == [] and calls["has_key"] is False)
t = ask("delete", "delete all guests")
check("generated DELETE only reaches the editor", "DELETE FROM guest" in t and "db-count" not in t)
check("…and is refused at Run", "Only SELECT" in run("DELETE FROM guest"))
check("unanswerable question explained", "No weather data here." in ask("none", "weather?"))
check("not logged in explained", "isn't logged in" in ask("login"))
check("empty question asked for", "Type a question first" in ask("ok", "   "))
nl2sql.find_cli = real_find
os.environ.pop("ANTHROPIC_API_KEY")

check("no /db screen changed the database file", md5() == before)

print("Home Screen task list:")
t = text(john.get("/"))
check("check-in task lists the live booking", "Erika Mustermann" in t)
check("cancelled arrival left out", "Tom Smith, Klipspringer" not in t)
check("menu replaces the tiles", 'class="menubar"' in t and 'class="sections"' not in t)
t = text(ally.get("/"))
check("Chef sees no check-in task", "check-in" not in t)
john.post("/todo/add", data={"title": "Fix the gate light", "priority": "High",
                             "due_date": "2000-01-01", "assigned_to": "6"})
john.post("/todo/add", data={"title": "Order printer paper", "priority": "Low"})
john.post("/todo/add", data={"title": "   ", "priority": "High"})
john.post("/todo/add", data={"title": "Bad priority", "priority": "Urgent!!"})
t = text(john.get("/"))
check("typed tasks shown, blanks and bad priorities rejected",
      "Fix the gate light" in t and "Order printer paper" in t and "Bad priority" not in t
      and sqlite3.connect(db_path).execute("SELECT COUNT(*) FROM todo").fetchone()[0] == 2)
check("overdue High task sorted first",
      t.index("Fix the gate light") < t.index("Prepare for") < t.index("Order printer paper")
      and "overdue" in t)
tid = sqlite3.connect(db_path).execute(
    "SELECT id FROM todo WHERE title='Order printer paper'").fetchone()[0]
john.post(f"/todo/{tid}/done")
t = text(said.get("/"))
check("done task moves to 'Done in the last day' (for everyone)",
      "<s>Order printer paper</s>" in t)
r = said.post(f"/todo/{tid}/undo")
check("someone who neither made nor finished the task can't undo it",
      r.status_code == 403 and sqlite3.connect(db_path).execute(
          "SELECT done_at FROM todo WHERE id=?", (tid,)).fetchone()[0] is not None)
john.post(f"/todo/{tid}/undo")
check("the person who finished it can undo it", sqlite3.connect(db_path).execute(
    "SELECT done_at FROM todo WHERE id=?", (tid,)).fetchone()[0] is None)
check("signed-out visitor can't add tasks",
      app.test_client().post("/todo/add", data={"title": "x"}).status_code == 302)

print(f"\nAll {passed} checks passed.")
