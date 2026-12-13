<!-- AIGILE-RECORD
kind: determination
stage: build
round: 2
schema_version: 1.1.0
superseded_by: none
-->

# Determination: build round 2

Reviewer seat (openai, codex-cli, gpt-6.1-sol) reviewed 462cce5..1ce913c (house clock and round-1 fixes). All three findings verified against the code and fixed in 7770969, each with a test.

| ID | Disposition |
| --- | --- |
| M1 | fixed in 7770969 - only the topmost Authentication-Results from a trusted authserv-id (default mx.google.com, PZ2_MAIL_AUTHSERV) counts |
| M2 | fixed in 7770969 - date-only legacy cancellation times become end of that day |
| M3 | fixed in 7770969 - baseline is the explicit bookings.state_baseline flag; an event must be strictly newer to override |

Since 1ce913c, also: tests/conftest.py runs named suites in their own process (80da1cd); design notes on intake routes (c59ca8f).
