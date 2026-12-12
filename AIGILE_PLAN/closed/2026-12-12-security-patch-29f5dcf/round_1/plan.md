<!-- AIGILE-RECORD
kind: plan
stage: plan
round: 1
schema_version: 1.1.0
superseded_by: none
-->

<!-- SECTION: plan/do -->
## Burst Plan
**Goal:** Close every security and correctness finding from the 2026-12-12 adoption review and make the fork run locally on Tom's Mac on synthetic data, with all test suites passing offline.
**CHARTER alignment:** Objectives "Patch all security findings from the 2026-12-12 adoption review" and "Run the fork locally with synthetic demo data for testing". Prepares (does not deliver) "Deploy to Railway".
**Streams:** single - `main`
**Next head:** AIGILE_PLAN/long-term/sequence.md has no `## Next` entry yet (fresh adoption); this burst is the first and matches the Orchestrator's instruction.

### Instruction

Tom (Orchestrator) instructed: fork John's IMS into tomspouse/PZ2-App and build our own version; run it locally on Tom's Mac for testing until the Railway account exists, then deploy to Railway as a demo for John; the public repo is accepted; patch all the vulnerabilities from the adoption review; ingest into AI-gile for a later rebuild. No AGV ids, Issue numbers or bundles were named.

### Which stream discharges each clause of the instruction

| Clause | Stream |
|---|---|
| C1 CSRF protection on every POST form | main |
| C2 GET /invoices/from-guest/<id> must not create an invoice | main |
| C3 No first-login account takeover (NULL password_hash) | main |
| C4 Login attempt rate limiting | main |
| C5 Serving hardening: env SECRET_KEY, cookie flags, host/port from env, gunicorn entry | main |
| C6 Guest invoice list totals include levy and VAT | main |
| C7 FX: failed live fetch retried, not cached all day; tests never reach the network; levy/VAT rates defined once | main |
| C8 Invoice PDF access limited to own invoices for clerks | main |
| C9 To-do undo limited to the person who completed it, its creator, or Director/Sysadmin | main |
| C10 No self-approval of one's own invoice | main |
| C11 Pinned requirements | main |
| C12 Synthetic seed DB and local run instructions | main |
| C13 Deploy to Railway | none, deferred until the Railway account exists (Orchestrator, 2026-12-12) |
| C14 The AI-gile rebuild | none, scope set in a later burst (CHARTER Objective) |
| C15 Make repo private | none, Orchestrator accepted public status |

### Architecture

Components touched: the Flask app factory and login (`app.py`), the auth helpers (`auth.py`), a new request-guard module (`security.py`: CSRF token + login throttle), invoices, todos, guests, fx, the templates that carry POST forms, and the three test suites. `AIGILE_DESIGN.md` is the unpopulated template for this repo, so there is no recorded design to check against; DESIGN changes owed: a short "Request security" entry (CSRF, throttle, first-login policy) written by the builder in this burst. No roles file is configured, so no architect signature is required.

### Stream main - security patch and local run
- Scope (files WRITTEN):
  - `security.py` (new)
  - `app.py`
  - `auth.py`
  - `invoices.py`
  - `todos.py`
  - `guests.py`
  - `fx.py`
  - `tax.py` (new: LEVY_RATE, VAT_RATE, line_totals helper)
  - `manage.py` (new: set-password CLI)
  - `seed_demo.py` (new: synthetic DB builder)
  - `schema_demo_rms.sql` (new: demo-only RMS table DDL)
  - `wsgi.py` (new)
  - `requirements.txt`
  - `templates/base.html`
  - `templates/login.html`
  - `templates/set_password.html`
  - `templates/guest_form.html`
  - `templates/approvals.html`
  - `templates/home.html`
  - `templates/db_sql.html`
  - `templates/invoice_price_search.html`
  - `templates/invoice_guest_search.html`
  - `templates/price_form.html`
  - `templates/invoice_form.html`
  - `templates/invoice_lines.html`
  - `test_phase2_regression.py`
  - `test_phase3.py`
  - `test_dbbrowser.py`
  - `test_security.py` (new)
  - `README.md` (new: local run)
  - `CHANGELOG.md`
  - `AIGILE_DESIGN.md`
- Excluded: `dbbrowser.py`, `nl2sql.py`, `pricelist.py` (beyond CSRF via templates), `pdfgen.py`, all `migration_*.sql`, `schema_for_tests.sql` (no schema change in this burst).
- Exports: `security.csrf_token()` (Jinja global), `security.init_app(app)`, `tax.LEVY_RATE`, `tax.VAT_RATE`, `tax.invoice_totals(rows)`; env vars `PZ2_SECRET_KEY`, `PZ2_HOST`, `PZ2_PORT`, `PZ2_SECURE_COOKIES`, `PZ2_FX_LIVE`, `PZ2_DB`.
- Dependency: none
- Executor: builder
- Work class: fix-known

**Shared files:** none (single stream)
**Integration gate:** an authenticated Director home page on the seeded DB shows the seeded check-ins and messages; `test_phase2_regression.py`, `test_phase3.py`, `test_dbbrowser.py` and the new `test_security.py` all pass with no network access; `seed_demo.py` builds a DB and the app serves the login page on 127.0.0.1:5001 from it; a grep shows every `method="post"` form carries the CSRF field.
**Deferred to next Burst:** Railway deployment (Procfile/railway.json, volume for SQLite); numbered-migration format (no schema change here); the rebuild.

## How it works

1. **CSRF (C1).** `security.py` keeps a per-session random token, exposes `csrf_token()` to templates, and a `before_request` hook rejects (400) any POST whose `csrf_token` form field or `X-CSRF-Token` header does not match, using `hmac.compare_digest`. Every POST form gets `<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">`. No new dependency (Flask-WTF not needed for one hidden field).
2. **from-guest (C2).** `GET /invoices/from-guest/<id>` renders the New-invoice screen with that guest preselected and a POST form to `invoices.start`; only the POST creates the draft.
3. **First login (C3).** A user with NULL `password_hash` can no longer claim the account by typing the name. Login refuses with "Your account has no password yet - ask the Sysadmin". Passwords are set by `python3 manage.py set-password <name>` (prompted, not echoed, min length 8). `/set-password` remains for a logged-in user changing their own password (current password required). No schema change.
4. **Throttle (C4).** In-process counter keyed by (the name normalised exactly as `get_user_by_name` matches it - stripped and case-folded - plus remote addr; M1): 5 failures in 15 minutes locks that key for 15 minutes; success clears it. The message does not reveal whether the name exists ("Name or password not recognised").
5. **Serving (C5).** Secret key from `PZ2_SECRET_KEY`, else the existing `instance/secret_key` file. `SESSION_COOKIE_HTTPONLY=True`, `SESSION_COOKIE_SAMESITE="Lax"`, `SESSION_COOKIE_SECURE` from `PZ2_SECURE_COOKIES=1`. `app.run` binds `PZ2_HOST` (default `127.0.0.1`, no longer `0.0.0.0`) and `PZ2_PORT` (default 5001). `wsgi.py` exposes `app` for gunicorn.
6. **Totals (C6, C7).** `tax.py` defines `LEVY_RATE = 0.02`, `VAT_RATE = 0.16` and one totals function; `invoices.compute` and the guest invoice list both use it, so the guest list shows the same grand total as the invoice. Submitted and approved invoices keep their submission-time tax treatment: the guest list totals them as line net (prices are snapshotted on `invoice_lines`) plus the stored `total_hospitality_tax` and `total_vat`; only drafts recompute from the live price list (M2).
7. **FX (C7).** A failed live fetch is retried after 30 minutes instead of being cached for the day. `PZ2_FX_LIVE=0` turns live fetching off; every test suite sets it, so tests never touch the network and `test_phase3` passes online.
8. **Access (C8, C9, C10).** `/invoices/<id>/document`: approver roles see any; a clerk sees only invoices they created. To-do undo: allowed for the user who completed it, its creator, or Director/Sysadmin, else 403. Approve: refused with a flash when `created_by` equals the approver.
9. **Requirements (C11).** Pin `flask`, `fpdf2`, `gunicorn` to the versions installed in the test venv.
10. **Local run (C12).** `seed_demo.py` builds `data/pz2_demo.sqlite3` (gitignored) from `schema_for_tests.sql` plus the migrations plus a new demo-only `schema_demo_rms.sql` (the `bookings`, `message`, `msg_cat`, `t_notifications`, `todo` DDL, taken from the `test_dbbrowser.py` fixtures; it never touches a real DB; M3), with synthetic users (one per role), guests, price list, currencies and a few bookings/messages, and writes generated demo passwords to `instance/demo_credentials.txt` (gitignored, mode 600). `README.md` gives the three commands to run it.

<!-- SECTION: plan/why -->
No schema change in this burst: the repo rule says existing migration files are John's historical record and the numbered-migration format is not decided yet; every fix above is achievable in application code. Self-approval is refused because the Duty Director gate exists to put a second person between raising and approving an invoice; with John as both Director and clerk in a small team, the Orchestrator may overrule this (named decision D1).
<!-- /SECTION: plan/why -->

## Integration

Existing behavioural expectations change where the fixes demand it (M4): `test_dbbrowser.py`'s undo-by-a-third-party case becomes two cases (unauthorised undo leaves the task done; creator or completer undo reopens it), and anonymous-POST checks carry a valid CSRF token so they still test the login redirect. Tests currently log in through the first-login flow (blank password then `/set-password`); their `login()` helpers change to set a hash directly in the throwaway DB, and every test POST carries the CSRF token through a small client wrapper that reads it from the session. New `test_security.py` covers: POST without token is 400 on every POST route; GET from-guest creates no invoice; NULL-password user cannot log in; 6th failed login is throttled; clerk cannot fetch another clerk's PDF; stranger cannot undo a to-do; approver cannot approve own invoice; guest list total equals invoice total including levy; a levy-flag change on the price list after submission leaves the submitted invoice's guest-list total unchanged; login with ` John` and `john ` counts against the same throttle.

Named decisions for the Orchestrator: **D1** refuse self-approval (recommended) or allow it; **D2** first-login via `manage.py set-password` (recommended) or a one-time setup code stored in a new column (needs a migration).
<!-- /SECTION: plan/do -->

<!-- SECTION: plan/provenance -->
## Alternatives considered and discarded

- **Flask-WTF / Flask-Limiter:** proper libraries, but two dependencies for one hidden field and one counter on a single-process demo; the hand-rolled versions are ~60 lines and fully tested.
- **One-time setup codes in a new `users` column:** stronger self-service onboarding, but needs a schema migration before the migration format is decided; deferred unless D2 picks it.
- **Two streams (security vs fx/totals/seed):** `invoices.py` and the test files are written by both, so the streams are not disjoint; collapsed to one.
<!-- /SECTION: plan/provenance -->
