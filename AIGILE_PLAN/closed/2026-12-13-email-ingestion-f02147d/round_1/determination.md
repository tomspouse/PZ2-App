<!-- AIGILE-RECORD
kind: determination
stage: plan
round: 1
schema_version: 1.1.0
superseded_by: none
-->

# Determination: plan round 1

Reviewer: Reviewer seat (openai, codex-cli, gpt-6.1-sol), critique at round_1/reviewer.md. Every finding was opened against the code and the CHARTER before disposition; all fourteen hold. All are acted on in the round-1 plan record. Two need an Orchestrator ruling, carried as named decisions D3 and D5.

| ID | Sev | Finding | Disposition | Rationale |
| --- | --- | --- | --- | --- |
| M1 | Critical | Delivery order can leave a cancelled booking confirmed | act | How it works 6: per-code reconciliation over all stored events by occurred_at; matrix rows for reversed order, re-booking, re-import |
| M2 | Critical | Guest names treated as identity | act | How it works 5: confirmation code is the only identity; namesake and repeat-guest rows; ambiguous messages stay unresolved |
| M3 | Material | Existing cancellations get a contradictory status | act | How it works 2: backfill from the existing rule, then todos.py, dbbrowser.py, nl2sql.py and test_dbbrowser.py move to bookings.status in stream schema |
| M4 | Material | Imported booking can vanish from occupancy | act | How it works 3: unit.airbnb_listing_name resolution, unresolved count, Unassigned panel on the board |
| M5 | Material | Automatic intake has no operational owner | act | How it works 8: watch command, launch.json entry, retry on failure, max-cycles unattended test; hosted service in Burst 6 |
| M6 | Material | Substitution boundary is email-specific | act | How it works 4: sources yield ReservationEvent; FakeEventSource acceptance row |
| M7 | Material | Live intake conflicts with synthetic-only constraint | act | Verified CHARTER line 36. New decision D5; live mail connected only after it; plan/why updated |
| M8 | Material | Token wallboard bypasses the role-gating Hard Spec | act | D3 now recommends a Wallboard role and kiosk login; secret link only with an explicit Hard Spec exception |
| M9 | Material | Historic import promised but limited to dry run | act | Clause C3 is calibration only; C3b import gated on D5 |
| M10 | Material | Synthetic fixtures can certify a wrong parser | act | Capability claim: real-mail intake only with a private calibration report; else synthetic intake is the claim |
| M11 | Material | Parser fixes cannot repair stored messages | act | message.raw_source plus `reprocess`; matrix row for unrecognised becoming linked |
| M12 | Minor | guest.origin does not exist | act | Verified: no origin column in the fork schema; the store writes none |
| M13 | Minor | test_phase2_regression embeds its own schema | act | Verified line 251; file added to stream board's scope |
| M14 | Minor | Migration and ledger not atomic | act | How it works 1: one BEGIN..COMMIT script per file including the ledger row; failing-migration matrix row |
