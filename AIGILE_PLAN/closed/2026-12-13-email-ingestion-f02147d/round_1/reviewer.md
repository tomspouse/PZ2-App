<!-- AIGILE-RECORD
kind: reviewer
stage: plan
round: 1
schema_version: 1.1.0
superseded_by: none
-->

1. **Critical — Import order can leave a cancelled booking confirmed**

   **Location:** “How it works,” §§3–5; input matrix rows “Cancellation, unknown code” and “Same Message-ID seen again.”

   **Failure mechanism:** A cancellation arrives before its confirmation. It is stored as unrecognised; the later confirmation creates a confirmed booking. Subsequent fetches skip both messages as duplicates, preserving the wrong state. Neither source defines event ordering or reconciliation; older confirmations can also overwrite newer dates.

   **Smallest change:** Require booking state to converge regardless of delivery order, including previously unmatched cancellations. Add acceptance cases for reversed order, delayed delivery and repeated imports.

   SCORE: id=M1 | severity=Critical | likelihood=4 | evidence=traced | novelty=5

2. **Critical — Guest names are treated as identity**

   **Location:** “How it works,” §5, “finds or creates the guest by name”; input matrix, “Guest message matching a booking by code or guest name.”

   **Failure mechanism:** Two unrelated guests with the same name acquire shared booking or message history. Name-only message matching is also ambiguous when one guest has multiple reservations. The existing `guest.fullname` is neither unique nor an external identity. Re-running ingestion preserves the incorrect links.

   **Smallest change:** Specify that names alone cannot establish guest or booking identity. Ambiguous matches must remain unresolved, with acceptance cases for namesakes and repeat guests.

   SCORE: id=M2 | severity=Critical | likelihood=4 | evidence=traced | novelty=4

3. **Material — Existing cancellations will acquire a contradictory status**

   **Location:** Stream `schema`, `bookings.status` default; “How it works,” §1; Integration claim that existing regression suites remain unchanged.

   **Failure mechanism:** Existing cancelled bookings receive `status='confirmed'` because no cancellation backfill is specified. Meanwhile, `HEAD:todos.py` and `HEAD:dbbrowser.py` continue detecting cancellations through `t_notifications` and message text. The wallboard and existing screens can disagree about the same reservation; newly ingested cancellations have no specified obligation to populate that legacy classification.

   **Smallest change:** Declare one cancellation rule, include historical backfill, and bring its existing consumers and regression coverage into scope.

   SCORE: id=M3 | severity=Material | likelihood=5 | evidence=traced | novelty=5

4. **Material — A successfully imported booking can disappear from room occupancy**

   **Location:** Stream `schema` exports; “How it works,” §§1, 2, 4 and 5.

   **Failure mechanism:** The parser extracts a listing name, but the store contract never defines how it resolves `unit_id`. The only stated backfill matches `bookings.suite` to unit names. An unmatched listing can therefore produce a stored booking with no room association, while a board driven through `unit_room` shows those rooms as available.

   **Smallest change:** Define listing-to-unit resolution, ownership of its configuration, and an explicit visible outcome for unresolved bookings. Include unmatched listings in the acceptance matrix.

   SCORE: id=M4 | severity=Material | likelihood=5 | evidence=traced | novelty=5

5. **Material — The automatic intake has no operational owner**

   **Location:** Goal, “arrive on their own”; stream `ingest` CLI exports; Integration gate.

   **Failure mechanism:** Shipping a `watch --every N` command does not start it. The existing documented server command runs only the web application. All acceptance checks can pass while nobody launches or restarts the watcher, leaving intake dependent on “Fetch now.”

   **Smallest change:** Name how the watcher starts, who owns it, its polling interval and restart behaviour. Require an unattended-arrival acceptance check for the environment delivered by this burst.

   SCORE: id=M5 | severity=Material | likelihood=4 | evidence=traced | novelty=4

6. **Material — The channel-manager substitution contract is email-specific**

   **Location:** Clause C2; “How it works,” §3, “yields raw RFC 822 bytes” and “another source with the same shape.”

   **Failure mechanism:** A channel manager supplies reservation events rather than Airbnb notification emails. Under this contract it must manufacture email content that the Airbnb parser understands, or require changes beyond replacing the source. The claimed substitution boundary excludes the intended replacement.

   **Smallest change:** Define the source boundary in terms that accommodate both email-derived and structured reservation events, and include a non-email substitution acceptance case.

   SCORE: id=M6 | severity=Material | likelihood=5 | evidence=traced | novelty=4

7. **Material — Live intake conflicts with the synthetic-only constraint**

   **Location:** Goal and clause C1; `plan/why`; named decision D4.

   **Failure mechanism:** `HEAD:AIGILE_CHARTER.md` says this fork holds synthetic data only, explicitly excluding John’s real guests, bookings and messages. The plan protects the historic export with private dry runs, but normal IMAP ingestion writes precisely those real records into the fork’s database. D4 requests new objectives without resolving this constraint.

   **Smallest change:** Add an explicit decision defining whether real data is permitted in a separately designated runtime database, and make the plan’s ingestion boundaries match that decision.

   SCORE: id=M7 | severity=Material | likelihood=5 | evidence=traced | novelty=4

8. **Material — The wallboard bypass requires a Hard Spec decision**

   **Location:** “How it works,” §6; decisions D3 and D4.

   **Failure mechanism:** `HEAD:AIGILE_CHARTER.md` requires every screen to be role-gated. A bearer-link wallboard intentionally bypasses that requirement. Approving an access preference under D3 and adding objectives under D4 does not explicitly amend the Hard Spec.

   **Smallest change:** Make D3 explicitly approve a scoped Hard Spec exception for `/board`, or retain role-gated access.

   SCORE: id=M8 | severity=Material | likelihood=5 | evidence=traced | novelty=3

9. **Material — Historic import is promised but restricted to a dry run**

   **Location:** Clause C3; `plan/why`, “John’s export is read only … in `--dry-run`”; “Deferred to next Burst,” John’s data migration in Burst 6.

   **Failure mechanism:** The clause-to-stream table marks historic import as discharged by `ingest`, while the privacy rule prohibits that export from being stored and the actual data migration is deferred. A working folder reader can satisfy the tests without fulfilling C3.

   **Smallest change:** Define C3 for this burst as private parser calibration only, or specify an authorized destination and acceptance criterion for the actual import. Align the goal, clause table and deferral.

   SCORE: id=M9 | severity=Material | likelihood=5 | evidence=traced | novelty=4

10. **Material — Synthetic fixtures can certify a parser that understands no actual notifications**

    **Location:** Parser §4; Integration gate; deferred calibration paragraph; decision D2.

    **Failure mechanism:** The parser and its fixtures can share incorrect assumptions about subjects, confirmation-code shape, date formats and listing names. Every gate passes because the fixtures encode those same assumptions. Allowing calibration to slip into Burst 2 leaves the automatic-Airbnb-intake claim untested.

    **Smallest change:** Require private calibration evidence before claiming real-mail intake complete; otherwise explicitly limit this burst’s delivered capability to synthetic ingestion.

    SCORE: id=M10 | severity=Material | likelihood=4 | evidence=theoretical | novelty=3

11. **Material — Parser fixes have no route to repair previously ingested messages**

    **Location:** Input matrix duplicate rule; deferred parser calibration; stream `ingest` CLI exports.

    **Failure mechanism:** An actual email is initially stored as unrecognised. Calibration later fixes its parser, but importing or fetching it again skips its existing Message-ID. The booking remains absent despite the parser now understanding the message.

    **Smallest change:** Define a controlled reprocessing contract and an acceptance case where a previously unrecognised stored message becomes a correctly linked booking after calibration.

    SCORE: id=M11 | severity=Material | likelihood=4 | evidence=traced | novelty=5

12. **Minor — The planned guest insert references a nonexistent column**

    **Location:** “How it works,” §5, guest creation with `origin='bookings'`; stream `schema` exports.

    **Failure mechanism:** `HEAD:schema_for_tests.sql` has no `guest.origin`; neither do the historical migrations used by `seed_demo.py`. Migration 0001 does not declare adding it. Following the planned insert therefore fails when creating the first guest.

    **Smallest change:** Either include `guest.origin` in the schema contract and migration coverage, or remove the write from the store contract.

    SCORE: id=M12 | severity=Minor | likelihood=5 | evidence=traced | novelty=4

13. **Minor — The unchanged regression-suite promise excludes a required schema consumer**

    **Location:** Stream file ownership; Integration, “`test_phase2_regression.py` keep[s] passing unchanged.”

    **Failure mechanism:** `HEAD:tests/test_phase2_regression.py` builds an embedded schema without a `message` table and requests `/guests/10/messages`. Replacing that route’s placeholder with the planned database query makes this test fail. Updating `schema_for_tests.sql` cannot repair its independent schema.

    **Smallest change:** Add this suite’s database setup to scope and require it to receive the new schema before exercising the Messages window.

    SCORE: id=M13 | severity=Minor | likelihood=5 | evidence=traced | novelty=5

14. **Minor — Migration execution and its ledger are not specified as atomic**

    **Location:** “How it works,” §1, “Each file wraps its statements in a transaction” and the separate `schema_migrations` record.

    **Failure mechanism:** If a migration commits before its ledger entry becomes durable, interruption leaves new columns present but the migration unrecorded. The next invocation retries its `ALTER TABLE` statements and fails. Applying a migration twice successfully does not test this interruption window.

    **Smallest change:** Require schema changes and their applied record to commit atomically, with an interruption-and-retry acceptance case.

    SCORE: id=M14 | severity=Minor | likelihood=3 | evidence=theoretical | novelty=4
