<!-- AIGILE-RECORD
kind: plan
stage: plan
round: 0
schema_version: 1.1.0
superseded_by: none
-->

<!-- SECTION: plan/do -->
## Burst Plan
**Goal:** Airbnb bookings, cancellations and guest messages arrive on their own from a dedicated Gmail mailbox into the database, rooms are modelled as bookable units (single rooms, pairs, whole house), and a read-only kitchen wallboard shows today's arrivals, departures and room occupancy.
**CHARTER alignment:** Objective "Guest messages window wired to the message table" (delivered by Stream C). Prepares "Deploy to Railway". Two new Objectives are proposed for Orchestrator approval at Step 7 (decision D4): "Bookings arrive automatically from Airbnb email (interim; channel manager later)" and "Kitchen wallboard of the residence".
**Streams:** three - `schema` first, then `ingest` and `board` in parallel
**Next head:** AIGILE_PLAN/long-term/sequence.md has no `## Next` entry; this burst is Burst 1 of the six-burst roadmap in the target design (https://claude.ai/artifact/6ahQRwMzZVU1kgun1EydEy), which matches the Orchestrator's instruction.

### Instruction

Tom (Orchestrator), 12-13 Dec 2026, by voice: replace John's laptop-based Airbnb intake, which will not survive production. Airbnb has no API for individual hosts, so use Airbnb's emails as the interim route, read from a free hosted Gmail account the server can access directly; a channel manager is the later production route. Get John's historic Airbnb emails as a dataset (email sent by Tom). Design the room data structure, including rooms let together in pairs. Later: a calendar of reservations, chargeable services (rooms, meals, drinks, trips), chat ordering with guest confirmation (Telegram for the prototype, WhatsApp later), invoices raised and approved through chat, a kitchen wallboard on the house's Linux box showing every guest, arrival, order and special request, and a rethink of the current unusable screens. Get the design right before building. No AGV ids, Issue numbers or bundles were named.

### Which stream discharges each clause of the instruction

| Clause | Stream |
|---|---|
| C1 Read Airbnb emails from a hosted Gmail mailbox into bookings, guests and messages | ingest |
| C2 Email is interim; the source must be swappable for a channel manager | ingest |
| C3 Import John's historic Airbnb emails | ingest |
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

Components touched: a new numbered-migration runner and the first migration (the format the previous burst deferred); a new `ingest` package (booking source interface, Gmail IMAP reader, .eml folder reader, Airbnb email parser, database writer, CLI); a new read-only `board` blueprint; a new mail-import status blueprint; the guest Messages window in `guests.py`; `seed_demo.py` and the test schema. `AIGILE_DESIGN.md` gets three sections owed by this burst: Data model (rooms and units), Ingestion (source interface, parser, idempotency), and Wallboard (token access). The builder of each stream writes its section. No roles file is configured, so no architect signature is required. The whole-system design this burst starts is the target design document linked above; it is not a repo file.

### Stream schema - migrations, rooms and units
- Scope (files WRITTEN):
  - `migrate.py` (new: runner)
  - `migrations/0001_rooms_units_ingest.sql` (new)
  - `manage.py` (adds `migrate` subcommand)
  - `schema_for_tests.sql`
  - `seed_demo.py`
  - `schema_demo_rms.sql` (deleted: its tables move into migration 0001)
  - `tests/test_migrations.py` (new)
  - `tests/test_security.py` (only where it references `schema_demo_rms.sql`)
  - `.aigile/test-suites.tsv`
  - `AIGILE_DESIGN.md` (Data model section)
- Excluded: every `migration_phase*.sql` (John's historical record, never edited), `ingest/`, `board.py`, `guests.py`, `app.py`.
- Exports: `migrate.apply(conn) -> list[str]` (applied names, in order); tables `room(id, name UNIQUE, beds, max_guests, is_active)`, `unit(id, name UNIQUE, airbnb_listing_name, is_active)`, `unit_room(unit_id, room_id, PK both)`, `ingest_run(id, started_at, finished_at, source, seen, stored, duplicates, unrecognised, skipped, error)`, `schema_migrations(name PK, applied_at)`; new columns `bookings.unit_id`, `bookings.status` ('confirmed'|'cancelled', default 'confirmed'), `bookings.source` ('airbnb_email'|'direct'|'manual', default 'manual'), `message.source_msg_id` (UNIQUE index), `message.channel` ('email'|'chat'|'manual').
- Dependency: none
- Executor: builder
- Work class: implement

### Stream ingest - the email reader
- Scope (files WRITTEN):
  - `ingest/__init__.py` (new: `run_once`, `default_source`)
  - `ingest/__main__.py` (new: `fetch`, `watch --every N`, `import <dir> [--dry-run]`)
  - `ingest/sources.py` (new: `BookingSource` protocol, `ImapSource`, `EmlDirSource`, `FakeSource`)
  - `ingest/airbnb.py` (new: parser)
  - `ingest/store.py` (new: database writes)
  - `tests/test_ingest.py` (new)
  - `tests/fixtures/airbnb/*.eml` (new, synthetic only)
  - `README.md` (mail setup section)
  - `AIGILE_DESIGN.md` (Ingestion section)
- Excluded: `migrate.py`, `migrations/`, `board.py`, `app.py`, `guests.py`, templates.
- Exports: `ingest.run_once(conn, source) -> RunResult(seen, stored, duplicates, unrecognised, skipped, error)`; `ingest.default_source() -> BookingSource | None` (None when `PZ2_MAIL_USER` or `PZ2_MAIL_PASSWORD` is unset); env `PZ2_MAIL_HOST` (default `imap.gmail.com`), `PZ2_MAIL_USER`, `PZ2_MAIL_PASSWORD` (a Gmail app password), `PZ2_MAIL_FOLDER` (default `INBOX`).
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
  - `app.py` (register the two blueprints, menu entry)
  - `tests/test_board.py` (new)
  - `AIGILE_DESIGN.md` (Wallboard section)
- Excluded: `ingest/` (called only through `ingest.run_once` and `ingest.default_source`), `migrate.py`, `migrations/`.
- Exports: `GET /board?token=<PZ2_BOARD_TOKEN>`; `GET /mail-import`, `POST /mail-import/fetch` (Director and Sysadmin only, CSRF as every POST).
- Dependency: schema; ingest's two exported functions (stubbed in its tests until ingest lands)
- Executor: builder
- Work class: implement

**Shared files:** `AIGILE_DESIGN.md` - each stream appends only its own named section; the coordinator merges at integration. `CHANGELOG.md` - written once by the coordinator at integration.
**Integration gate:** all suites pass offline (`python3 -m pytest`); `python3 seed_demo.py --force` builds a demo DB whose `/board` shows arrivals, departures and every room; importing the fixture folder twice stores the same rows as once; a fixture cancellation marks its booking cancelled; `migrate.apply` on a copy of the demo DB applied twice applies nothing the second time.
**Deferred to next Burst:** calendar, running tabs, orders and services (Burst 2); Telegram bots (Bursts 3, 4); back office redesign (Burst 5); Railway, kiosk setup and John's data migration (Burst 6). Parser calibration against John's real emails happens when his export arrives, inside this burst if before probe, else as the first item of Burst 2.

## How it works

1. **Migrations (schema).** `migrations/NNNN_name.sql` files run in name order; `migrate.apply` records each in `schema_migrations` and skips any already recorded, so a migration runs exactly once per database. SQLite has no `ADD COLUMN IF NOT EXISTS`; the once-only record is what makes `ALTER TABLE ... ADD COLUMN` safe. Each file wraps its statements in a transaction. 0001 creates the RMS tables with `IF NOT EXISTS` (they exist on John's master DB, not on a fresh one), then the new tables and columns, and backfills `bookings.unit_id` where `bookings.suite` matches a unit name.
2. **Rooms and units (schema).** A guest books a unit; a unit is one room or a set of rooms let together. Occupancy is computed per room through `unit_room`, so two units sharing a room can never both show as free. The demo DB gets Ndovu, Klipspringer and Tembo, a unit per room and one pair.
3. **Sources (ingest).** `BookingSource.messages()` yields raw RFC 822 bytes. `ImapSource` logs in with the app password over IMAP SSL and reads every message whose `From` is an Airbnb address, read-only (no flags changed, no deletes). `EmlDirSource` reads a folder of `.eml` files (John's export, the test fixtures). `FakeSource` holds bytes in memory for tests. A channel manager later becomes another source with the same shape.
4. **Parser (ingest).** Classifies by subject and body: reservation confirmed, reservation cancelled, reservation changed, guest message, payout, other. Extracts confirmation code (`HM` + 8 characters), guest name, listing name, check-in, check-out, party size, amount paid and payout where present. HTML bodies are reduced to text with the standard library. No new dependency.
5. **Store (ingest).** Every Airbnb email becomes one `message` row (`channel='email'`, `source_msg_id` = its Message-ID), whatever its type. A confirmation inserts or updates the booking by confirmation code and finds or creates the guest by name (origin 'bookings'). A cancellation sets `status='cancelled'`. Each run writes one `ingest_run` row.
6. **Wallboard (board).** `/board` needs no login: it is served only when `PZ2_BOARD_TOKEN` is set and the `token` query parameter matches it (`hmac.compare_digest`), else 404. It shows today's arrivals, departures, every room with its current guest, the next 7 days, the page's own time, and a warning when the last successful `ingest_run` is older than 30 minutes. Large type, dark background, refresh every 60 seconds, no controls, no amounts.
7. **Screens (board).** The guest Messages window lists that guest's `message` rows, newest first. `/mail-import` shows the last 20 runs, totals and the emails not understood, with a Fetch now button that runs `ingest.run_once(conn, ingest.default_source())` and reports the result; with no mail settings it says so instead of failing.

### Input-shape matrix (ingest and board)

| Input | Outcome | Test |
|---|---|---|
| Confirmation with a new code | booking and guest created, message linked | yes |
| Confirmation for a known code with changed dates | booking updated, message linked | yes |
| Cancellation, known code | booking status cancelled | yes |
| Cancellation, unknown code | message stored, counted unrecognised, listed | yes |
| Guest message matching a booking by code or guest name | message linked to guest and booking | yes |
| Guest message matching nothing | message stored with no guest, listed | yes |
| Airbnb email of an unknown type | stored raw, counted unrecognised | yes |
| Same Message-ID seen again | skipped, counted duplicate | yes |
| No Message-ID header | id = SHA-256 of date, sender, subject and body | yes |
| Malformed or undecodable MIME | stored with what decodes, counted unrecognised; the run continues | yes |
| Sender not an Airbnb address | skipped, counted, not stored | yes |
| IMAP login fails or the server is unreachable | run records the error, CLI exits 1, board shows the stale warning | yes (FakeSource raising) |
| Mail settings unset | `default_source()` is None; Fetch now and CLI say so, exit 2 | yes |
| `PZ2_BOARD_TOKEN` unset | `/board` 404 | yes |
| Wrong or missing token | `/board` 404 | yes |
| Correct token | `/board` 200 | yes |

<!-- SECTION: plan/why -->
Real guest data never enters the repo or its tests: the GitHub repo is public by Orchestrator decision, and the repo rule says the fork runs on synthetic data only. John's export is read only from a private folder outside the repo, in `--dry-run`, and every parser fix arrives with a new made-up fixture. The IMAP reader never changes or deletes mail, because the mailbox also forwards to John and is his record. The board is a 404, not a login page, without its token, because it hangs in a kitchen and its only access control is that long link.
<!-- /SECTION: plan/why -->

## Integration

Stream schema lands first and its test proves the runner. Streams ingest and board then build in parallel against the schema; board's Fetch now test stubs `ingest.run_once` until ingest lands, then runs against `FakeSource`. The coordinator merges the three `AIGILE_DESIGN.md` sections, writes `CHANGELOG.md`, and runs the integration gate. `test_dbbrowser.py` and `test_phase2_regression.py` keep passing unchanged: new columns are additive and the browser's RMS section gains no new table names.

Named decisions for the Orchestrator:
- **D1 Mailbox access:** IMAP with a Gmail app password (recommended: standard library, no Google Cloud project; needs 2-Step Verification on the account), or the Gmail API with OAuth (no password on the server, but a Google Cloud project and consent screen).
- **D2 Calibration data:** synthetic fixtures now, calibrated privately against John's export when it arrives (recommended), or wait for the export before building the parser.
- **D3 Wallboard access:** secret link with no login (recommended for a kitchen screen), or a staff login on the kiosk.
- **D4 CHARTER:** add the two Objectives named under CHARTER alignment.
<!-- /SECTION: plan/do -->

<!-- SECTION: plan/provenance -->
## Alternatives considered and discarded

- **Direct Airbnb API:** not open to individual hosts.
- **iCal feed:** free and official, but dates only; no guest names, amounts or messages.
- **Inbound-email webhook (Postmark, Mailgun):** pushes instead of polling, but needs a public address and a paid or domain-verified plan; IMAP works from Tom's Mac today.
- **Room as the bookable thing, pairs as a tag:** cannot stop a pair and one of its rooms both showing free; units with a room list can.
- **One stream:** ingest and board write disjoint files once the schema is fixed, so they run in parallel after it.
- **Migrations in manage.py only:** the runner is imported by seed_demo and the tests as well, so it lives in its own module.
<!-- /SECTION: plan/provenance -->
