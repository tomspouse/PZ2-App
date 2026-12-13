# AIGILE_DESIGN.md

How this system is BUILT. Peer of `AIGILE_CHARTER.md`, which holds vision, objectives and the
constraints a burst can violate.

## The boundary, because it is the whole point of having two files

A **hard spec** is a non-negotiable constraint a burst can VIOLATE - "no hardcoded family
dependencies in the skills layer", "role independence is by model family". You can check
whether a burst broke one.

**Design** is how the thing is built: architecture, feature sets, metric definitions,
configuration references. You cannot violate a feature list, only implement it or not.

Content drifts into the CHARTER because everything feels non-negotiable while you are writing
it. In `aigile-canonical` that drift reached 38,905 bytes of design sitting in `## Hard
Specs`, read in full at `/ag-plan` Step 1 by every burst in every managed repo - 60% of the
entire mandatory read. This file exists so that content has somewhere correct to go.

## When to read it

**Not at `/ag-plan` Step 1.** It is deliberately absent from `scripts/ag-brief-state`. If it
were in the default read it would be the CHARTER again under another name.

**Mandatory when a burst's scope names anything this file describes.** That trigger lives in
`/ag-plan` Step 1 and `/ag-challenge --plan` so it fires without anyone remembering it - "read
it when designing" is an intention, and an intention is not a mechanism.

## Sections

Add sections as the design acquires them. Suggested starting shape:

## Architecture

<!-- Components and how they fit together. -->

Flask app (`app.py`) with one blueprint per section (guests, pricelist,
invoices, dbbrowser, todos), one SQLite database (`db.py`, foreign keys on
per connection), server-rendered Jinja templates. Roles gate every route
through `auth.roles_required`.

### Request security

- **CSRF.** `security.py` keeps one random token per session and a
  `before_request` hook refuses (400) any non-GET request without it, from
  the `csrf_token` form field or the `X-CSRF-Token` header. Templates add the
  field with `csrf_token()`. State never changes on a GET.
- **First passwords.** Set only by the Sysadmin (`manage.py set-password`);
  a user with no password cannot sign in. `/set-password` changes a signed-in
  user's own password and needs the current one.
- **Login throttle.** In-process: 5 failures per (normalised name, address)
  in 15 minutes locks that pair. Names normalise exactly as the users lookup
  matches them. One process only; a multi-worker server would need shared
  state.
- **Separation of duties.** No one approves an invoice they raised.
- **Tax.** Rates live in `tax.py`. Submitted and approved invoices keep the
  levy and VAT stored at submission; drafts recompute from the price list.

## Metrics

<!-- What is measured, how it is computed, and what a number means. -->

## Configuration reference

<!-- Roles, profiles, and the files that hold them. -->

## Data model

- **Rooms and units.** `room` is a physical room. `unit` is what a guest books: one room, a pair let together, or the whole house. `unit_room(unit_id, room_id)` maps each unit to its rooms, so a pair unit and a single share a room and occupancy is computed per room, never per unit. `unit.airbnb_listing_name` is how an Airbnb email finds its unit; `bookings.unit_id` is NULL when none matches.
- **One cancellation rule.** `bookings.status` ('confirmed' | 'cancelled') is the only cancellation rule; the home task list, the /db reports and the English-to-SQL prompt all read it. `bookings.state_at` is when the event that set the state occurred.
- **Ingest columns.** `message.source_msg_id` (unique), `channel`, `raw_source`, `parse_state`; `bookings.source`; `ingest_run` records each import run.
- **Migrations.** `migrations/NNNN_name.sql`, applied in name order by `migrate.apply` (`python3 manage.py migrate` for a real DB). Each file runs as one script `BEGIN; <file>; INSERT INTO schema_migrations ...; COMMIT;`, so the change and its ledger row commit together or not at all; files carry no BEGIN/COMMIT of their own and are never edited once applied. SQLite lacks `ADD COLUMN IF NOT EXISTS`, so the runner provides it: such a statement is skipped when the column exists and run as a plain ADD COLUMN otherwise (checked against the schema before the file runs). `migration_phase*.sql` are John's historical record and stay untouched. `schema_for_tests.sql` is the base schema; suites needing the RMS tables call `migrate.apply` after loading it.

## Ingestion

**Boundary.** The store consumes only `ReservationEvent`s (`ingest/sources.py`): kind (confirmed, cancelled, changed, message, payout, unrecognised), confirmation code, guest, listing, dates, party, amounts, `occurred_at` (UTC, the email Date header), `source_msg_id`, text and `raw`. Sources: `MailboxSource` (IMAP SSL, READONLY, `BODY.PEEK[]`, never changes or deletes mail, remembers read UIDs within a process), `EmlDirSource`, `FakeMailbox` (same parsing path, in-memory), `FakeEventSource` (non-email, the channel-manager path). An email source counts non-Airbnb mail in `skipped`; `run_once` reads it.

**Parser.** `ingest/airbnb.py` is table-driven: `SUBJECT_RULES` (subject shape to kind, named groups) and `FIELD_LABELS` (body label to field). Calibrating against real mail means editing those two tables. It never raises: unknown Airbnb type or undecodable MIME gives an `unrecognised` event; a non-Airbnb sender gives nothing. No Message-ID: id is SHA-256 of date, sender, subject, body.

**Store.** Each new `source_msg_id` becomes a `message` row (IN, channel email, `raw_source`, `parse_state`); a repeat is a duplicate. Non-email events store their JSON in `raw_source` so they reconcile the same way. Cancellations get the 'Cancellation' `t_notifications` type so legacy queries still work.

**Identity.** The confirmation code is the only booking identity. A new code with no booking creates a new guest (no `origin`, no merge); a name never links two bookings. A code-less guest message links by guest name + listing + stay dates only when exactly one booking matches, else it stays unresolved. A listing matching no `unit.airbnb_listing_name` gives `unit_id` NULL and counts unresolved.

**Ordering.** After each run every touched code is reconciled from all its stored events (re-parsed from `raw_source`) ordered by `occurred_at`: per field, the latest confirmed/changed value wins; status is that of the latest confirmed-or-cancelled event; `state_at` is the latest deciding event's time. A cancellation with no booking waits unresolved and applies when the confirmation lands. Forward, reversed and repeated imports give the same state (tested).

**Reprocessing and operation.** `reprocess [--all]` re-parses stored raw_source with the current parser and reconciles, so a parser fix repairs stored mail. `run_once` never raises on source errors: it records them on its `ingest_run` row (UTC timestamps, `error` NULL only for a clean run); `watch` records a failed poll, sleeps and retries. `calibrate <dir>` prints only counts by kind and subject shapes with capitalised words and numbers masked.

**Trust and baselines.** Mail from a mailbox source (`MailboxSource`, `FakeMailbox`; `require_auth=True`) is accepted only when the topmost `Authentication-Results` header names a trusted authserv-id (first segment; default `mx.google.com`, env `PZ2_MAIL_AUTHSERV` comma-separated; Gmail is the supported receiver, and header position alone is not provenance) and shows `dkim=pass` with `header.i`/`header.d` at airbnb.com or a subdomain; otherwise it is counted in `skipped` and not stored. `EmlDirSource` (operator-supplied folder) does not require it. Reconcile treats the booking's stored `(status, state_at)` as a baseline event exactly when `bookings.state_baseline = 1` (set by migration 0004 for migrated cancellations, including databases that already ran 0003; a date-only message date becomes end of that day, other values are converted to UTC `YYYY-MM-DD HH:MM:SS`): only a status event strictly newer than `state_at` overrides it, which clears the flag so later imports see ordinary events; a NULL `state_at` is older than every event. Each run also reconciles the codes of messages still unresolved (a failed run heals on the next), and re-evaluates code-less messages (linked ones too): exactly one match links, otherwise unresolved with links cleared. `booking_date` is the earliest confirmation's date; the guest name follows the latest detail event but is written only to a guest row used by no other booking, on a booking whose source is `airbnb_email` (booking_date likewise, for other sources only when empty). A failed IMAP FETCH raises and leaves the UID unseen.

## Wallboard

`/board` (board.py, templates/board.html) is a standalone read-only page for the kitchen screen: no app menu, no controls, no money, dark background, `<meta http-equiv="refresh" content="60">`. Access is `roles_required("Wallboard", "Director", "Sysadmin")`; migration 0002 adds the Wallboard role. A user holding only Wallboard is sent to /board at login and gets a permanent session of 90 days (`PERMANENT_SESSION_LIFETIME`, set in `app.login`); every other user's session is unchanged, and the role opens no other screen.

Content, all from `bookings` with `status = 'confirmed'` (cancelled never shown): arrivals (check_in = today), departures (check_out = today), every active room with the guest(s) whose unit covers it (`unit_room`, check_in <= today < check_out, so a pair unit holds both rooms), an Unassigned panel (confirmed, `unit_id` NULL, staying or arriving within 7 days), arrivals in the next 7 days. Stale warning: shown when no `ingest_run` row has `finished_at` set and `error` NULL within the last 30 minutes ("Mail not checked since <local time>", or "Mail not checked yet" with no clean run). `ingest_run` timestamps without a zone are read as UTC.

`/mail-import` (mail_import.py; Director, Sysadmin) lists the last 20 runs, totals, and messages whose `parse_state` is unrecognised or unresolved (date and subject only, never `raw_source`). `POST /mail-import/fetch` (CSRF) calls `ingest.default_source()` and `ingest.run_once(conn, source)`, imported lazily; with no source it flashes that mail settings are not configured.

### Intake routes (2026-12-13)

The dedicated mailbox may never be set up, so intake does not depend on it. Routes, best first:
A. a dedicated Gmail account John creates, with a forwarding filter from his inbox;
B. Tom creates the account and John only adds the forwarding filter (preferred ask);
C. read one label of John's own inbox (`PZ2_MAIL_FOLDER=<label>`, app password on his account; less private);
D. John's Claude saves Airbnb emails as .eml files to a shared folder, imported with `python -m ingest import <dir>` (scheduled sync not built);
E. Airbnb's iCal link for dates only (not built; calendar and wallboard safety net, no names or amounts).
A to C use `MailboxSource` and the DKIM check; D uses `EmlDirSource`, which is operator-supplied and exempt from it.
