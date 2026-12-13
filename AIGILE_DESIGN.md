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
- **Migrations.** `migrations/NNNN_name.sql`, applied in name order by `migrate.apply` (`python3 manage.py migrate` for a real DB). Each file runs as one script `BEGIN; <file>; INSERT INTO schema_migrations ...; COMMIT;`, so the change and its ledger row commit together or not at all; files carry no BEGIN/COMMIT of their own and are never edited once applied. `migration_phase*.sql` are John's historical record and stay untouched. `schema_for_tests.sql` is the base schema; suites needing the RMS tables call `migrate.apply` after loading it.
