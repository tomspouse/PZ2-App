<!-- AIGILE-RECORD
kind: reviewer
stage: probe
round: 1
schema_version: 1.1.0
superseded_by: none
-->

# UI review: security-patch (probe)

## Design contract: none in this repo; the app's own house style (static/style.css, leaf green #1f5c46 / gold #c9a45c, per TASK_db_browser.md) is the benchmark. The P33 base contract is not applied: this is a client app with its own established look.
## Dev server: .venv/bin/python app.py, PZ2_DB=data/pz2_demo.sqlite3, http://localhost:5001 (launch config pz2-demo-5001); synthetic demo DB from seed_demo.py. Browser: built-in browser pane.

## Surfaces seen
Verdict: PASS (every changed surface rendered signed in, at the levels it serves)

### /login (signed out) at 1280x800
| Check | Result | Evidence |
|-------|--------|----------|
| Renders | PASS | Sign in card with new copy "Ask the Sysadmin to set your first password" |
| Hidden CSRF field present | PASS | hidden input found in the form |
| Real sign-in through the form | PASS | Ben (Invoice Clerk) and Amina (Director, Duty Director) both reached Home |
| Console errors | PASS | none |

### /set-password at 1440x900 (Invoice Clerk)
| Check | Result | Evidence |
|-------|--------|----------|
| Renders as "Change your password" with current/new/again fields | PASS | screenshot |
| Password link in masthead | PASS | masthead shows Home, Password, Sign out |

### /invoices/from-guest/<id> at 1440x900 (Invoice Clerk)
| Check | Result | Evidence |
|-------|--------|----------|
| Shows guest and Start invoice button; no draft created by the GET | PASS | screenshot; test_security confirms no row |
| Start invoice / Select POST creates the draft with CSRF | PASS | Select on guest search created draft 1 (EUR, live rate) |

### /guests/<id>/invoices at 1440x900 (Invoice Clerk)
| Check | Result | Evidence |
|-------|--------|----------|
| Total column formats to 2 decimals | PASS | draft row shows 0.00 |

### Home, /invoices/approvals, /db/sql at 1280x800 (Director + Duty Director)
| Check | Result | Evidence |
|-------|--------|----------|
| Home task list (check-ins, messages, to-dos) on seeded data | PASS | screenshot: 4 check-ins, unlinked message, 2 to-dos |
| Approvals empty state | PASS | "Nothing waiting" |
| Free SQL POST with CSRF runs a query | PASS | Guests by nationality returned 8 rows |
| Console errors | PASS | none on any page |

## Design intent (Step 3 plan)
Colour: existing leaf-green masthead and gold accent; new elements reuse existing classes (card, lede, btn-select). Type: existing serif body and headings. Layout: centred card column as on other forms. Signature: unchanged; this burst adds no new visual element beyond a confirmation card. Motion: none. Design lenses skipped: frontend-design, design:* , dataviz, artifact-diagramming not invoked - the burst adds no new visual design, only copy and one confirmation card built from existing classes.

## Mockup parity
No accepted mockups.

## Implementation gaps
| Area | Finding | Severity | Recommended fix |
|------|---------|---------|----------------|
| Copy | The from-guest confirmation card reuses btn-select (small); a primary-sized button would match the importance of the step | Low | Use the primary button class on Start invoice in a later UI pass |

## Confirmed correct
- All 17 POST forms carry the CSRF field; real browser submissions succeed (login, guest select, Free SQL).
- New login and change-password copy is plain and specific.
- No console errors on any rendered page.
- New elements use existing classes only; no new colours or fonts.

## Next build action
Make Start invoice a primary button.

Tabs closed: none closed - the seed tab and the pz2-demo-5001 server are left running on purpose so Tom can use the local demo.
