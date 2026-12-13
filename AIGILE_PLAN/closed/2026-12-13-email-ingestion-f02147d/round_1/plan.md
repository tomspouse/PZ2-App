<!-- AIGILE-RECORD
kind: plan
stage: plan
round: 1
schema_version: 1.1.0
superseded_by: none
-->

<!-- SECTION: plan/do -->
## Burst Plan
**Goal:** Airbnb bookings, cancellations and guest messages arrive unattended from a dedicated Gmail mailbox into the database and converge to the right state whatever order the emails come in; rooms are modelled as bookable units (single rooms, pairs, whole house); and a role-gated kitchen wallboard shows today's arrivals, departures and room occupancy.
**CHARTER alignment:** Objective "Guest messages window wired to the message table" (delivered by Stream board). Prepares "Deploy to Railway". Needs two Orchestrator rulings on the CHARTER before live mail is connected (D5 real data) and, only if the secret-link option is chosen, before the board ships (D3). Two new Objectives are proposed (D4): "Bookings arrive automatically from Airbnb email (interim; channel manager later)" and "Kitchen wallboard of the residence".
**Streams:** three - `schema` first, then `ingest` and `board` in parallel
**Next head:** AIGILE_PLAN/long-term/sequence.md has no `## Next` entry; this burst is Burst 1 of the six-burst roadmap in the target design (https://claude.ai/artifact/6ahQRwMzZVU1kgun1EydEy), which matches the Orchestrator's instruction.
**Round 1:** revised after the independent plan challenge (round_1/reviewer.md); every finding is acted on, see round_1/determination.md.

### Instruction

Tom (Orchestrator), 12-13 Dec 2026, by voice: replace John's laptop-based Airbnb intake, which will not survive production. Airbnb has no API for individual hosts, so use Airbnb's emails as the interim route, read from a free hosted Gmail account the server can access directly; a channel manager is the later production route. Get John's historic Airbnb emails as a dataset (email sent by Tom). Design the room data structure, including rooms let together in pairs. Later: a calendar of reservations, chargeable services (rooms, meals, drinks, trips), chat ordering with guest confirmation (Telegram for the prototype, WhatsApp later), invoices raised and approved through chat, a kitchen wallboard on the house's Linux box showing every guest, arrival, order and special request, and a rethink of the current unusable screens. Get the design right before building. No AGV ids, Issue numbers or bundles were named.

### Which stream discharges each clause of the instruction

| Clause | Stream |
|---|---|
| C1 Read Airbnb emails from a hosted Gmail mailbox into bookings, guests and messages | ingest |
| C2 Email is interim; the source must be swappable for a channel manager | ingest |
| C3 John's historic Airbnb emails: private parser calibration in this burst | ingest |
| C3b Import John's history into a live database | none, needs ruling D5 first; if D5 allows it before probe, ingest's `import` command does it, else Burst 6 |
| C4 Room data structure, including rooms let together | schema |
| C5 Kitchen wallboard showing guests, arrivals and rooms | board |
| C6 Wallboard shows orders and special requests | none, orders do not exist until Burst 2 (target design roadmap) |
| C7 Calendar view of reservations | none, Burst 2 (target design roadmap) |
| C8 Chargeable services: rooms, meals, drinks, trips | none, Burst 2 (target design roadmap) |
| C9 Chat ordering and invoices with approval (Telegram, later WhatsApp) | none, Bursts 3 and 4 (target design roadmap) |
| C10 Rethink the unusable screens | none, Burst 5, design mockups first (target design roadmap) |
| C11 Create the Gmail account | none, Tom does it: Google requires phone verification and a CAPTCHA |
| C12 Emails to John | none, drafted in Tom's Gmail outside the code |

### Architecture

Components touched: a new numbered-migration runner and the first migration (the format the previous burst deferred); a new `ingest` package (reservation-event model, mailbox and folder readers, Airbnb email parser, reconciling store, CLI with an unattended watcher); a role-gated `board` blueprint; a mail-import status blueprint; the guest Messages window; the three existing consumers of the cancellation rule (`todos.py`, `dbbrowser.py`, `nl2sql.py`); `seed_demo.py` and the test schemas. `AIGILE_DESIGN.md` gets three sections owed by this burst: Data model (rooms, units, booking status), Ingestion (event model, identity, ordering, reprocessing), and Wallboard (access). The builder of each stream writes its section. No roles file is configured, so no architect signature is required.

### Stream schema - migrations, rooms, units and the one cancellation rule
- Scope (files WRITTEN):
  - `migrate.py` (new: runner)
  - `migrations/0001_rooms_units_ingest.sql` (new)
  - `manage.py` (adds `migrate` subcommand)
  - `schema_for_tests.sql`
  - `seed_demo.py`
  - `schema_demo_rms.sql` (deleted: its tables move into migration 0001)
  - `todos.py` (cancellation rule reads `bookings.status`)
  - `dbbrowser.py` (same)
  - `nl2sql.py` (prompt describes `bookings.status`)
  - `tests/test_migrations.py` (new)
  - `tests/test_dbbrowser.py` (schema setup and cancellation expectations)
  - `tests/test_security.py` (only where it references `schema_demo_rms.sql`)
  - `.aigile/test-suites.tsv`
  - `AIGILE_DESIGN.md` (Data model section)
- Excluded: every `migration_phase*.sql` (John's historical record, never edited), `ingest/`, `board.py`, `guests.py`, `app.py`.
- Exports: `migrate.apply(conn) -> list[str]` (applied names, in order); tables `room(id, name UNIQUE, beds, max_guests, is_active)`, `unit(id, name UNIQUE, airbnb_listing_name UNIQUE, is_active)`, `unit_room(unit_id, room_id, PK both)`, `ingest_run(id, started_at, finished_at, source, seen, stored, duplicates, unrecognised, skipped, unresolved, error)`, `schema_migrations(name PK, applied_at)`; new columns `bookings.unit_id`, `bookings.status` ('confirmed'|'cancelled'), `bookings.source` ('airbnb_email'|'direct'|'manual'), `bookings.state_at` (time of the event that set the current state), `message.source_msg_id` (UNIQUE index), `message.channel` ('email'|'chat'|'manual'), `message.raw_source` (the original email, for reprocessing), `message.parse_state` ('linked'|'unresolved'|'unrecognised').
- Dependency: none
- Executor: builder
- Work class: implement

### Stream ingest - the reservation-event reader
- Scope (files WRITTEN):
  - `ingest/__init__.py` (new: `run_once`, `default_source`, `ReservationEvent`)
  - `ingest/__main__.py` (new: `fetch`, `watch --every N [--max-cycles N]`, `import <dir> [--dry-run]`, `reprocess [--unrecognised|--all]`, `calibrate <dir>`)
  - `ingest/sources.py` (new: `EventSource` protocol, `MailboxSource`, `EmlDirSource`, `FakeEventSource`, `FakeMailbox`)
  - `ingest/airbnb.py` (new: email to `ReservationEvent` parser)
  - `ingest/store.py` (new: event writes and per-booking reconciliation)
  - `tests/test_ingest.py` (new)
  - `tests/fixtures/airbnb/*.eml` (new, synthetic only)
  - `README.md` (mail setup and watcher section)
  - `.claude/launch.json` (adds the local watcher entry beside the app)
  - `AIGILE_DESIGN.md` (Ingestion section)
- Excluded: `migrate.py`, `migrations/`, `board.py`, `app.py`, `guests.py`, templates.
- Exports: `ReservationEvent(kind, confirmation_code, guest_name, listing_name, check_in, check_out, party, guest_paid, payout, currency, occurred_at, source_msg_id, text, raw)` with kind in confirmed, cancelled, changed, message, payout, unrecognised; `ingest.run_once(conn, source) -> RunResult(seen, stored, duplicates, unrecognised, skipped, unresolved, error)`; `ingest.default_source() -> EventSource | None`; env `PZ2_MAIL_HOST` (default `imap.gmail.com`), `PZ2_MAIL_USER`, `PZ2_MAIL_PASSWORD` (a Gmail app password), `PZ2_MAIL_FOLDER` (default `INBOX`), `PZ2_MAIL_EVERY` (watcher seconds, default 300).
- Dependency: schema
- Executor: builder
- Work class: implement

### Stream board - wallboard and screens
- Scope (files WRITTEN):
  - `board.py` (new: `/board` blueprint)
  - `templates/board.html` (new)
  - `mail_import.py` (new: `/mail-import` status page and Fetch now POST)
  - `templates/mail_import.html` (new)
  - `guests.py` (Messages window reads `message`)
  - `templates/guest_related.html`
  - `app.py` (register the two blueprints, menu entry, long session for the Wallboard role)
  - `migrations/0002_wallboard_role.sql` (new: the Wallboard role)
  - `tests/test_board.py` (new)
  - `tests/test_phase2_regression.py` (its embedded schema gains the `message` table; the Messages-window check reads real rows)
  - `AIGILE_DESIGN.md` (Wallboard section)
- Excluded: `ingest/` (called only through `ingest.run_once` and `ingest.default_source`), `migrate.py`, `migrations/0001_*`.
- Exports: `GET /board` (Wallboard, Director and Sysadmin roles); `GET /mail-import`, `POST /mail-import/fetch` (Director and Sysadmin only, CSRF as every POST).
- Dependency: schema; ingest's exported functions (stubbed in its tests until ingest lands)
- Executor: builder
- Work class: implement

**Shared files:** `AIGILE_DESIGN.md` - each stream appends only its own named section; the coordinator merges at integration. `CHANGELOG.md` - written once by the coordinator at integration. `migrations/` - schema owns 0001, board owns 0002; the runner applies both in name order.
**Integration gate:** all suites pass offline (`python3 -m pytest`); `python3 seed_demo.py --force` builds a demo DB whose `/board`, signed in as the Wallboard user, shows arrivals, departures, every room and an Unassigned panel; the fixture folder imported in forward order, reversed order and twice gives the same booking states; a fixture cancellation marks its booking cancelled on the board, the home screen and the database browser alike; a watcher with `--max-cycles 2` picks up a message injected between cycles with no manual step; `migrate.apply` on a copy of the demo DB applied twice applies nothing the second time.
**Capability claim:** the burst may claim real-mail intake only with a private calibration report against John's export (counts by event kind, unrecognised count, unresolved count, no guest data). Without the export by probe, it claims synthetic intake and calibration becomes Burst 2's first item.
**Deferred to next Burst:** calendar, running tabs, orders and services (Burst 2); Telegram bots (Bursts 3, 4); back office redesign and guest merge (Burst 5); Railway, the watcher as a hosted service, kiosk setup and John's data migration (Burst 6).

## How it works

1. **Migrations (schema).** `migrations/NNNN_name.sql` run in name order. For each, the runner executes one script `BEGIN; <file>; INSERT INTO schema_migrations ...; COMMIT;`, so the schema change and its record commit together or not at all, and a recorded migration is never run again. 0001 creates the RMS tables with `IF NOT EXISTS` (they exist on John's master DB, not on a fresh one), then the new tables and columns.
2. **One cancellation rule (schema).** `bookings.status` is the only rule. 0001 backfills `status='cancelled'` for every booking the existing message-text rule (`todos.BOOKING_CANCELLED`) finds cancelled, before that rule is removed; `todos.py`, `dbbrowser.py` and `nl2sql.py` then read `bookings.status`. The ingest store also gives cancellation emails the 'Cancellation' notification type, so John's own queries keep working.
3. **Rooms and units (schema).** A guest books a unit; a unit is one room or a set of rooms let together. Occupancy is computed per room through `unit_room`, so two units sharing a room never both show free. A booking finds its unit by `unit.airbnb_listing_name` = the email's listing name (set in the back office from John's answers; the demo DB seeds three rooms, a unit each and one pair). A booking whose listing matches no unit is stored with `unit_id` NULL, counted unresolved, listed on the mail-import page and shown in the board's Unassigned panel, never silently left off.
4. **Events (ingest).** Every source yields `ReservationEvent`s; the store consumes only events. `MailboxSource` reads Airbnb emails over IMAP SSL with the app password, read-only (no flags changed, no deletes), and turns each into an event through `ingest/airbnb.py`. `EmlDirSource` does the same for a folder of `.eml` files. A channel manager later becomes a source that emits events directly from its API; `FakeEventSource` proves that path with no email involved.
5. **Identity (ingest).** The confirmation code (`HM` + 8 characters) is the only booking identity. A guest is the one linked to that booking; a new booking with no linked guest creates a new guest, and a name alone never links two bookings to one guest (merging is a back-office act in Burst 5). A guest message links to a booking by confirmation code, or by guest name plus listing plus stay dates when that yields exactly one booking; anything ambiguous is stored `unresolved` and listed.
6. **Ordering (ingest).** After each run, every confirmation code the run touched is reconciled from all its stored events in `occurred_at` order (the email's Date header): the latest of confirmed or changed sets dates and amounts, and a cancellation stands unless a later confirmation re-books it. A cancellation that arrives before its confirmation waits, unresolved, and is applied when the confirmation lands. The result is the same in any delivery order and on any re-import.
7. **Reprocessing (ingest).** Each email's raw source is kept in `message.raw_source`. `python -m ingest reprocess --unrecognised` re-parses stored emails with the current parser and reconciles what they touch, so a parser fix repairs emails already stored. `calibrate <dir>` runs the parser over a private folder and prints only counts and the subjects' shapes (codes and names masked), never guest data.
8. **Unattended running (ingest).** `python -m ingest watch` polls every `PZ2_MAIL_EVERY` seconds and survives a failed poll (records it, sleeps, retries). In this burst it runs on Tom's Mac as a second entry in `.claude/launch.json` beside the app, owned by whoever starts the app; README gives the command. Burst 6 makes it a hosted Railway service with restart on failure. The board's stale warning (no successful run for 30 minutes) is what tells the kitchen it has stopped.
9. **Wallboard (board).** `/board` is role-gated like every screen: 0002 adds a Wallboard role, and a kiosk user holding only that role signs in once on the kitchen box; that role's session lasts 90 days. It shows today's arrivals, departures, every room with its current guest, an Unassigned panel, the next 7 days, the page's own time and the stale warning. Large type, dark background, refresh every 60 seconds, no controls, no amounts.
10. **Screens (board).** The guest Messages window lists that guest's messages, newest first. `/mail-import` shows the last 20 runs, totals, and the unrecognised and unresolved emails, with a Fetch now button; with no mail settings it says so instead of failing.

### Input-shape matrix (ingest and board)

| Input | Outcome | Test |
|---|---|---|
| Confirmation with a new code | booking and a new guest created, message linked | yes |
| Confirmation for a known code with later changed dates | booking updated, message linked | yes |
| Older confirmation arriving after a newer change | ignored for state (older `occurred_at`), message linked | yes |
| Cancellation, known code | booking status cancelled | yes |
| Cancellation before its confirmation | stored unresolved, applied when the confirmation lands; final status cancelled | yes |
| Re-booking confirmation after a cancellation | status confirmed again | yes |
| Two guests with the same name, different codes | two guests, two bookings, nothing shared | yes |
| Repeat guest, new code | new guest row; no automatic merge | yes |
| Guest message with a code | linked to that booking and its guest | yes |
| Guest message, name plus listing plus dates match exactly one booking | linked | yes |
| Guest message matching none or several | stored unresolved, listed | yes |
| Listing name matching no unit | booking stored with no unit, counted unresolved, on the Unassigned panel | yes |
| Airbnb email of an unknown type | stored raw, unrecognised; becomes linked after a parser fix and `reprocess` | yes |
| Same Message-ID seen again | skipped, counted duplicate | yes |
| No Message-ID header | id = SHA-256 of date, sender, subject and body | yes |
| Malformed or undecodable MIME | stored with what decodes, unrecognised; the run continues | yes |
| Sender not an Airbnb address | skipped, counted, not stored | yes |
| Non-email event from `FakeEventSource` | booking stored exactly as from email | yes |
| IMAP login fails or server unreachable | run records the error; `fetch` exits 1; `watch` sleeps and retries; board shows the stale warning | yes |
| Mail settings unset | `default_source()` is None; Fetch now and CLI say so, exit 2 | yes |
| Migration with a failing statement | no schema change and no record; a fixed retry succeeds | yes |
| `/board` not signed in | redirect to login | yes |
| `/board` signed in without Wallboard, Director or Sysadmin | 403 | yes |
| `/board` as Wallboard user | 200 | yes |

<!-- SECTION: plan/why -->
Real guest data never enters the repo or its tests: the GitHub repo is public by Orchestrator decision. Whether real data may sit in a separate runtime database at all is a CHARTER constraint today ("this fork holds synthetic data only"), so live mail is connected only after ruling D5; until then the mailbox reader is built and tested on synthetic mail only, and `calibrate` reads John's export without storing it. The IMAP reader never changes or deletes mail, because the mailbox also forwards to John and is his record. A name never establishes identity, because the existing `guest.fullname` is not unique and wrong links survive every re-import.
<!-- /SECTION: plan/why -->

## Integration

Stream schema lands first and its test proves the runner, the backfill and the cancellation rule across its three consumers. Streams ingest and board then build in parallel; board's Fetch now test stubs `ingest.run_once` until ingest lands, then runs against `FakeMailbox`. The coordinator merges the three `AIGILE_DESIGN.md` sections, writes `CHANGELOG.md`, and runs the integration gate. Guest creation writes no `origin` column: the fork's schema has none, and the board and screens do not need one.

Named decisions for the Orchestrator:
- **D1 Mailbox access:** IMAP with a Gmail app password (recommended: standard library, no Google Cloud project; needs 2-Step Verification on the account), or the Gmail API with OAuth (no password on the server, but a Google Cloud project and consent screen).
- **D2 Calibration data:** synthetic fixtures now, calibrated privately against John's export when it arrives (recommended), or wait for the export before building the parser.
- **D3 Wallboard access:** a Wallboard role and a kiosk user who signs in once (recommended: keeps the Hard Spec that every screen is role-gated), or a secret link with no login (needs an explicit Hard Spec exception for `/board`).
- **D4 CHARTER Objectives:** add "Bookings arrive automatically from Airbnb email (interim; channel manager later)" and "Kitchen wallboard of the residence".
- **D5 Real data:** amend the constraint "this fork holds synthetic data only" to "the repo and its tests hold synthetic data only; real data lives only in a runtime database outside the repo (on Tom's Mac, later the Railway volume)" (recommended: the point of this burst is live intake), or keep synthetic-only and connect live mail in a later burst.
<!-- /SECTION: plan/do -->

<!-- SECTION: plan/provenance -->
## Alternatives considered and discarded

- **Direct Airbnb API:** not open to individual hosts.
- **iCal feed:** free and official, but dates only; no guest names, amounts or messages.
- **Inbound-email webhook (Postmark, Mailgun):** pushes instead of polling, but needs a public address and a paid or domain-verified plan; IMAP works from Tom's Mac today.
- **Sources yielding raw email bytes:** the first draft's boundary; a channel manager delivers events, not emails, so the boundary moved to `ReservationEvent`.
- **Matching guests by name:** simpler, but links namesakes; the confirmation code is the only identity Airbnb gives.
- **Room as the bookable thing, pairs as a tag:** cannot stop a pair and one of its rooms both showing free; units with a room list can.
- **Secret-link wallboard:** no kiosk login, but breaks the role-gating Hard Spec; kept as the D3 alternative.
- **One stream:** ingest and board write disjoint files once the schema is fixed, so they run in parallel after it.
- **Migrations in manage.py only:** the runner is imported by seed_demo and the tests as well, so it lives in its own module.
<!-- /SECTION: plan/provenance -->
