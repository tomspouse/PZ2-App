# PZ2 IMS — Changelog

## 2026-12-13 - Claude Code (for Tom, fork) - Airbnb mail intake, rooms, kitchen wallboard

- Schema changes now ship as numbered migrations (`migrations/NNNN_name.sql`,
  `python3 manage.py migrate`); each applies atomically with its ledger row.
  0001 adds rooms, units (single room, pair, whole house), booking status,
  source and unit, and message fields for intake; 0002 adds the Wallboard role.
  `schema_demo_rms.sql` is gone (its tables are in 0001).
- One cancellation rule: `bookings.status`. Home, /db and Ask in English read
  it; 0001 backfills it from the old message-text match.
- `python -m ingest` reads Airbnb emails from a Gmail mailbox (IMAP, app
  password, read-only): fetch, watch, import, reprocess, calibrate. Bookings
  reach the same state whatever order emails arrive in; only the confirmation
  code identifies a booking.
- `/board`: kitchen wallboard (Wallboard role, 90-day kiosk login): arrivals,
  departures, room occupancy, unassigned bookings, stale-mail warning.
- `/mail-import`: intake runs, unfiled emails, Fetch now. The guest Messages
  window shows stored messages.

## 2026-12-12 — Claude Code (for Tom, fork) — security patch and local demo

- Forged-form protection: every POST needs the session's CSRF token
  (`security.py`); all 17 forms carry it. The after-new-guest link no longer
  creates an invoice on a GET.
- Login: a user with no password can no longer claim the account by typing
  the name; the Sysadmin sets first passwords with
  `python3 manage.py set-password <name>`. `/set-password` is now "change my
  password" and needs the current one. Five failed logins in 15 minutes per
  name and address lock that pair out; the message no longer says whether the
  name exists.
- Serving: secret key from `PZ2_SECRET_KEY` (else the instance key file),
  HttpOnly + SameSite=Lax cookies, `PZ2_SECURE_COOKIES=1` for HTTPS, dev
  server binds `PZ2_HOST`/`PZ2_PORT` (default 127.0.0.1:5001, was 0.0.0.0),
  `wsgi.py` for gunicorn. Requirements pinned.
- Access: clerks open only their own invoice PDFs; a to-do is reopened only
  by whoever completed or created it, or a Director/Sysadmin; nobody approves
  an invoice they raised.
- Totals: levy and VAT rates live in `tax.py`. The guest Invs window shows
  the full total (levy and VAT included); submitted and approved invoices keep
  their submission-time tax, so later price-list edits can't change them.
- Exchange rates: a failed live fetch is retried after 30 minutes instead of
  being skipped for the day; `PZ2_FX_LIVE=0` turns live rates off.
- Tests: shared `testkit.py` (no network, CSRF-aware client, direct
  password setup); new `test_security.py`. Four suites now.
- Demo: `seed_demo.py` builds `data/pz2_demo.sqlite3` from made-up data
  (`schema_demo_rms.sql` supplies the booking/message tables), with random
  demo passwords in `instance/demo_credentials.txt`. See README.md.
- Test suites moved to `tests/`; run all four with `python3 -m pytest`
  (`pip install -r requirements-dev.txt` first). Each runs in its own process.
- Review fixes: `seed_demo.py` ignores `PZ2_DB` and writes only the demo
  database and its login file; the login throttle forgets names never tried again; a user
  with no password gets the same message as a wrong password.
- No schema change.

## 2026-11-18 — Claude Code (for John) — Database Browser tests

- New suite `test_dbbrowser.py` (92 checks, throwaway DB): role gate
  (Chef/Clerk 403, Free SQL Directors only), all four /db screens, bad table
  / row / report names 404, `password_hash` never shown (pages, sort, filter,
  free SQL), writes refused and impossible even past the SELECT check,
  row cap and time limit, CSV downloads, English->SQL with a stand-in
  `claude` (never the real CLI, no usage spent), Home Screen task list.
  Also checks the database file is unchanged by every /db request.
- Run all THREE suites before calling a change done:
  `python3 test_phase2_regression.py`, `python3 test_phase3.py`,
  `python3 test_dbbrowser.py`.

## 2026-11-18 — Claude Code (for John) — Free SQL: ask in plain English

- `/db/sql` now has two tabs: "1 · Ask in English" and "2 · Check & run SQL".
  A question goes to Claude through the local Claude Code CLI (`claude -p`,
  logged in with John's Claude account — no API key), run with all tools
  and connectors switched off (`--tools "" --strict-mcp-config`), personal
  settings ignored, no session saved, in an empty temp folder. Verified
  with Claude Code 2.1.327. Claude gets the database STRUCTURE
  only (`password_hash` removed) and the notification-type names; the SQL
  comes back into the editor with a plain-English explanation and runs only
  when Run is pressed, through the same read-only guards as typed SQL.
  New module `nl2sql.py`.
- SETUP on each machine: install Claude Code and log in once (`claude` in
  Terminal). If installed somewhere unusual, set PZ2_CLAUDE_CLI to its path.
  Without it the tab says what is missing; typed SQL keeps working offline.
- No schema change.

## 2026-11-18 — Claude Code (for John) — Database Browser screen 4

- `/db/sql` (Directors only, not Sysadmin): run one SELECT / WITH statement,
  up to 1,000 rows, with Download CSV and three example queries. Link on the
  Database overview, shown to Directors only. Template `db_sql.html`.
- Protection beyond the read-only connection: a dedicated connection with an
  SQLite authorizer that allows only reading (no writes, PRAGMA, ATTACH or
  extensions) and refuses `users.password_hash`, plus a 5-second time limit.
  SQLite error text is shown when a query fails.
- Decimal numbers are shown rounded (max 6 places) in all browser grids;
  CSV downloads keep the exact values. No schema change.

## 2026-11-18 — Claude Code (for John) — Database Browser screen 3

- `/db/query`: saved reports (QUERIES dict in `dbbrowser.py`) — Future
  bookings, Messages by notification type, A guest's history, Invoices
  awaiting approval, Unlinked messages by notification type. Results as a
  table plus **Download CSV** (`/db/query.csv`, full text, Excel-friendly).
  Template `db_query.html`; link from the Database overview.
- Cancelled bookings: there is no cancelled flag on `bookings`, so a booking
  counts as cancelled when an Airbnb "Cancellation" message mentions its
  confirmation code (`todos.BOOKING_CANCELLED`). Used by Future bookings,
  A guest's history (marked CANCELLED), and the Home check-in task, which
  previously listed cancelled arrivals.
- No schema change.

## 2026-11-18 — Claude Code (for John) — Database Browser screen 2

- `/db/table/<name>`: browse any table, 50 rows per page, sort by clicking a
  column, filter "column contains text", long text cut to 120 characters,
  stored files shown as their size. `/db/table/<name>/<id>`: the full row,
  with links to the rows its foreign keys point to.
- Table and column names are checked against the real table list and
  PRAGMA table_info before use; `users.password_hash` cannot be shown,
  sorted or filtered. Read-only connection as before. No schema change.
- Templates `db_table.html`, `db_row.html`; overview table names now link.

## 2026-11-18 — Claude Code (for John) — Home Screen task list + menu bar

- SCHEMA CHANGE: new `todo` table (`migration_phase4_todo.sql`), applied to
  the master DB after backup `data/pz2_ims_backup_20261118.sqlite3`.
  `schema_for_tests.sql` updated. No existing table changed.
- Home Screen is now a prioritized task list (`todos.py`, `templates/home.html`):
  automatic tasks from the data (invoices awaiting approval, your draft
  invoices, check-ins in the next 7 days, messages not linked to a booking),
  shown by role, merged with typed-in to-dos (priority High/Normal/Low,
  optional due date and person, Done / Undo). Sorted by priority, then due date.
- The Home Screen tiles moved to a menu bar under the header on every page
  (`base.html`, context processor in `app.py`). Placeholder sections
  (Reports, User admin) are not shown in the menu until they are built.
- Merge note for Ben: run `migration_phase4_todo.sql` on your copy.

## 2026-11-18 — Claude Code (for John) — Database Browser screen 1

- Database Browser, screen 1 (`/db`, Tables overview): new blueprint
  `dbbrowser.py` using its own read-only SQLite connection (`mode=ro`), template
  `templates/db_overview.html`, small CSS addition in `static/style.css`.
  Registered in `app.py`; new "Database" tile on the Home Screen for Director
  and Sysadmin. No schema change.
