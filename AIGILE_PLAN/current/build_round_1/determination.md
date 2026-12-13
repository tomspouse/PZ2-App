<!-- AIGILE-RECORD
kind: determination
stage: build
round: 1
schema_version: 1.1.0
superseded_by: none
-->

# Determination: build round 1

Reviewer seat (openai, codex-cli, gpt-6.1-sol) reviewed f02147d..462cce5. Every finding opened against the code and confirmed; all fixed in cf2d989 with a failing-first test each. Fixes are to Material and Minor findings, so no re-review is owed (Review economy).

| ID | Disposition |
| --- | --- |
| M1 | fixed in cf2d989 - mailbox mail accepted only with topmost Authentication-Results dkim=pass for airbnb.com; folder imports exempt |
| M2 | fixed in cf2d989 - migration 0003 dates legacy cancellations; reconcile treats stored state as a baseline |
| M3 | fixed in cf2d989 - unresolved codes re-reconciled every run |
| M4 | fixed in cf2d989 - failed FETCH raises and the UID is retried |
| M5 | fixed in cf2d989 - code-less links re-evaluated each run; ambiguous ones unlinked |
| M6 | fixed in cf2d989 - empty UPDATE skipped |
| M7 | fixed in cf2d989 - booking_date and guest name recomputed order-independently; shared or manual guests untouched |
| M8 | fixed in cf2d989 - cross-year ranges parse correctly |

Also fixed during probe, found by the coordinator in the browser and the time sweep: mail-import showed UTC times (f500eaa); a Wallboard-only user could open the Home Screen (462cce5); business dates followed the server's clock, wrong on a UTC host (c547869, 7 call sites).
