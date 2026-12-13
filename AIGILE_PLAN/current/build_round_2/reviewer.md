<!-- AIGILE-RECORD
kind: reviewer
stage: build
round: 2
schema_version: 1.1.0
superseded_by: none
-->

1. **M1 — Authentication trusts header position without establishing the issuer.** [ingest/airbnb.py:144](/Users/toms/dev/PZ2/ingest/airbnb.py:144) ignores the `authserv-id` and accepts any topmost `dkim=pass header.i=@airbnb.com`. `MailboxSource` supports arbitrary IMAP hosts: on a receiver that preserves sender-supplied headers without prepending its own result, an attacker can supply that header and create or cancel bookings.

   SCORE: id=M1 | severity=Material | likelihood=2 | evidence=traced | novelty=4

   No patch: define and enforce the supported receiver’s authentication trust boundary; checking header order alone cannot establish provenance.

2. **M2 — Date-only cancellation baselines permit same-day reinstatement.** [migrations/0003_booking_state_baseline.sql:7](/Users/toms/dev/PZ2/migrations/0003_booking_state_baseline.sql:7) copies legacy `message.date` unchanged; the schema permits date-only values. Reconciliation compares that value lexically against full UTC timestamps. A baseline of `2026-12-15` therefore loses to an original confirmation at `2026-12-15 06:00:00`, even when cancellation happened later that day. The cancelled stay becomes confirmed again.

   SCORE: id=M2 | severity=Material | likelihood=4 | evidence=traced | novelty=4

   No patch: the migration needs an explicit policy for unknown cancellation times; the missing time cannot be recovered mechanically.

3. **M3 — An equal timestamp disables baseline protection.** [ingest/store.py:127](/Users/toms/dev/PZ2/ingest/store.py:127) considers the baseline event-derived whenever **any** stored event shares its timestamp. Start with a migrated cancellation at `2026-12-15 06:00:00`, then import a confirmation bearing that exact timestamp: `baseline` becomes false and the booking becomes confirmed. This violates the stated rule that an event must be newer than the baseline to override it.

   SCORE: id=M3 | severity=Material | likelihood=2 | evidence=traced | novelty=4

   No patch: baseline provenance needs a durable representation; timestamp equality cannot distinguish a migrated cancellation from event-derived state.

FILES_OPENED:
ingest/store.py
migrations/0001_rooms_units_ingest.sql (outside the diff)
ingest/airbnb.py
dbbrowser.py
ingest/sources.py
tests/fixtures/airbnb/17_malformed.eml
.aigile/test-suites.tsv (outside the diff)
ingest/__init__.py
VERDICT: REQUEST_CHANGES — Authentication provenance and cancellation-baseline handling remain unsafe.
FILES_INSPECTED:
.aigile/manifests/f02147d74b2ef140713f9e79cfde7f20f1702961.json
AIGILE_DESIGN.md
AIGILE_PLAN/current/artefact/plan.html
AIGILE_PLAN/current/build_round_1/determination.md
AIGILE_PLAN/current/build_round_1/reviewer.md
AIGILE_PLAN/current/iteration.md
AIGILE_STATUS.md
README.md
board.py
clock.py
db.py
dbbrowser.py
ingest/__init__.py
ingest/airbnb.py
ingest/sources.py
ingest/store.py
mail_import.py
migrations/0003_booking_state_baseline.sql
nl2sql.py
templates/board.html
templates/mail_import.html
tests/fixtures/airbnb/01_confirmed_amina.eml
tests/fixtures/airbnb/02_altered_amina.eml
tests/fixtures/airbnb/03_confirmed_ben.eml
tests/fixtures/airbnb/04_cancelled_ben.eml
tests/fixtures/airbnb/05_rebooked_ben.eml
tests/fixtures/airbnb/06_confirmed_cara.eml
tests/fixtures/airbnb/07_cancelled_cara.eml
tests/fixtures/airbnb/08_confirmed_amina_namesake.eml
tests/fixtures/airbnb/09_message_with_code.eml
tests/fixtures/airbnb/10_message_by_name.eml
tests/fixtures/airbnb/11_message_nomatch.eml
tests/fixtures/airbnb/12_confirmed_unmatched_listing.eml
tests/fixtures/airbnb/13_unknown_type.eml
tests/fixtures/airbnb/14_payout.eml
tests/fixtures/airbnb/16_no_message_id.eml
tests/fixtures/airbnb/17_malformed.eml
tests/fixtures/airbnb/18_forged_confirmed.eml
tests/fixtures/airbnb/19_altered_cara_renamed.eml
tests/test_board.py
tests/test_clock.py
tests/test_ingest.py
todos.py
migrations/0001_rooms_units_ingest.sql
.aigile/test-suites.tsv
