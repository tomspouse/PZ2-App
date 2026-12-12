# Task: Database Browser (read-only) for the PzApp

## Goal

A new section of the existing Flask app that lets John and the team look at
what is in the database and run simple queries — without opening Terminal or
typing sqlite3 commands. Read-only: it must be impossible to change data from
these screens.

## Build it as

- A new blueprint `dbbrowser.py`, mounted at `/db`, registered in app.py like
  the existing blueprints (guests, pricelist, invoices).
- Templates in `templates/db_*.html`, extending `base.html`, reusing
  `static/style.css` (leaf green #1f5c46 / gold #c9a45c house style).
- Access: `@roles_required("Director", "Sysadmin")` — the same decorator the
  other sections use. Add a "Database" tile on the Home Screen for those roles
  (see SECTIONS in app.py).
- Open the database READ-ONLY for every query in this blueprint:
  `sqlite3.connect(f"file:{path}?mode=ro", uri=True)` — do not reuse the
  read-write connection from db.py. This is the safety net: even a bug cannot
  write.

## Screens

1. **/db — Tables overview.** Every table with its row count; click a table
   to browse it. Group: IMS (guest, price_list, invoice, invoice_lines,
   category, currency), RMS (bookings, message, msg_cat, t_notifications),
   Security (users, role, link_user_role, permissions). Never show
   users.password_hash anywhere.

2. **/db/table/<name> — Browse a table.** Columns from PRAGMA table_info.
   50 rows per page with next/previous. Sort by clicking a column header.
   A simple filter box: "column contains text". Long text (message.orig_txt)
   truncated to 120 chars in the grid, full text on a row-detail page
   (/db/table/<name>/<id>). Validate <name> against the real table list —
   never interpolate user input into SQL; column names likewise must be
   checked against PRAGMA table_info before use.

3. **/db/query — Saved queries.** A dropdown of ready-made reports, each a
   named SELECT stored in a Python dict in dbbrowser.py. Start with:
   - Future bookings (check_in >= today, not cancelled): check-in, check-out,
     nights, ref, guest, party size, suite, guest_paid, host_payout
   - Messages by notification type (t_notification_id + type name + count)
   - A guest's history: pick a guest → their bookings and messages
   - Invoices awaiting approval (status = 'submitted')
   - Unlinked messages (booking_id IS NULL), grouped by notification type
   Results shown as a table, with a **Download CSV** button.

4. **/db/sql — Free SQL (Directors only, optional stretch).** A textarea that
   runs one SELECT statement against the read-only connection. Reject anything
   that is not a single statement starting with SELECT or WITH; cap results at
   1,000 rows; show the SQLite error text if it fails. The read-only
   connection is the real guarantee — the SELECT check is just politeness.

## Definition of done

- All four screens work against the real master DB (read-only).
- Both test suites still pass; add a small test file `test_dbbrowser.py`
  covering: role gate (non-Director gets 403), a table page renders,
  a bad table name 404s, password_hash never appears, a write attempt via
  /db/sql is refused.
- CHANGELOG.md updated.
- John can do everything from the browser at http://127.0.0.1:5001/db.

## Working method

- The dev server may already be running in another Terminal tab — after
  changing Python files, ask John to restart it (Ctrl+C, then `pz2app`)
  rather than starting your own on 5001.
- Build screen 1 first, show John, then continue — he reviews as you go.
