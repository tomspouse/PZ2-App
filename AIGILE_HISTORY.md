# AIGILE_HISTORY.md

Full Burst archive. Mutable until the NEXT burst ships on top of it. Used for retrospectives and pattern mining.
AIGILE_STATUS.md keeps the rolling last 5 for quick context.
This file keeps everything.

<!-- Entry format:

### [YYYY-MM-DD] Burst: <name>

**Built:** <what was built>
**Verify:** PASS | FAIL
**Steer:** <decision>
**Learnings:** <optional - non-obvious insights, corrections promoted, friction encountered>

-->

### [2026-12-13] Burst: email-ingestion

**Built:** Airbnb mail intake behind a source interface (IMAP read-only with DKIM trust from Gmail's own Authentication-Results, .eml folder import, fakes for tests), per-confirmation-code reconciliation with a durable cancellation baseline; rooms/units schema and numbered migration runner (0001-0004, ADD COLUMN IF NOT EXISTS); role-gated kitchen wallboard with kiosk fence; mail-import page; house clock (PZ2_TZ, default Africa/Nairobi).
**Verify:** PASS - 8 suites green; build review 7 rounds, 15 findings all fixed, round 7 PASS_CLEAN.
**Steer:** Ship to dev (Orchestrator "Go ahead").
**Learnings:** Editing an unreleased migration in place still strands any database that ran it - add a new migration instead. The probe gate's FIX_OF parser expects "M1 -" but the Reviewer writes "M1 —", so no fix ever binds and every fix drew a re-review (canonical defect, to report).

### [2026-12-12] Burst: security-patch
**Built:** CSRF on every form, login throttle, no self-service first login, env-driven config and gunicorn entry, correct guest invoice totals, FX retry and offline tests, shared tax constants, clerk PDF and to-do undo access checks, no self-approval, pinned requirements, and a synthetic demo seed for local running.
**Verify:** PASS (4/4 suites, 60 security checks; UI checked signed in; build review PASS_CLEAN after 4 rounds, 5 findings fixed)
**Steer:** Ship (Tom, 2026-12-12)
**Learnings:** The demo-data script drew three consecutive review findings on argument handling; removing options beat hardening them. Mutation testing is not configured for this repo's Python.
