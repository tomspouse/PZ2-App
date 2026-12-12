# Pumzika-Tu IMS — Phase 2

Everything from stage 1 (login, first-login password, role-aware Home
Screen) plus the Guest and Price-List entry, edit and search screens.

## What's new

- **Guests** (Invoice Clerk, Director, Sysadmin): search by name, email or
  address; add and edit guests. Name, phone and email are mandatory and
  SAVE stays grey until they're filled; duplicate emails are refused.
  Each row has the three history buttons from the spec: Msgs (blue),
  Invs (green, real invoice totals), Notes (orange).
- **Price list** (view: Chef, Manager, Duty Manager, Director, Sysadmin;
  add/edit: Chef, Director, Sysadmin): search by Menuref or description;
  add and edit items with category, unit of measure (KRA eTIMS), tax
  code, tourism levy and an optional item image. New Menurefs must be
  exactly 6 characters and unique — a live "Already used" warning appears
  as you type. Legacy shorter Menurefs on existing items are tolerated.
- A "Not allowed" page when someone opens a screen their role doesn't
  permit.

## Upgrading from stage 1

1. **Run the migration once** on the master database (it adds the
   guest Preferred-currency and Notes columns and seeds the currency and
   category lists):

       sqlite3 ~/IMS_dev/data/pz2_ims.sqlite3 < migration_phase2.sql

2. Replace the app folder with this one. The venv from stage 1 works
   unchanged — nothing new to install.
3. Start it the same way as before (python3 app.py, or the pz2app alias).

Test-site copies (Kenya, Germany) don't run the migration themselves:
John runs it on the master, then ships a fresh zip with the migrated
database inside `data/`, and the teams replace their folder wholesale.
Their install steps are otherwise identical to stage 1.

## Deferred by design (so testers know)

- The Msgs window is real but always empty — guest-linked emails arrive
  in a later phase.
- Price-change approvals (the pending_price workflow in the schema) come
  with the Approvals screen; in Phase 2, edits by permitted roles apply
  directly.
- Guest deactivation isn't in the schema, so all guests are listed.
- The Guest Search "select" flow returns to the Invoice Generation
  Screen — that screen is the next phase; for now search opens the
  guest's edit screen instead.

## Revision B (John's review changes)

After migration_phase2.sql, ALSO run migration_phase2b.sql once (check
the unit-code mapping comment inside it first):

    sqlite3 ~/IMS_dev/data/pz2_ims.sqlite3 < migration_phase2b.sql

It adds the small item Name field (table + entry screen, under Menuref),
replaces the unit-of-measure codes with PC, EA, BO, BX, CR, HUR, NET
(no default, blank allowed; John's document explains usage), and makes
the tourism levy default to YES for new items. Tax code already
defaulted to No VAT. An optional commented line at the bottom sets all
active items' levy to YES in one go.

## Self-test

    python3 test_phase2.py

Builds its own throwaway database (never touches the real one) and walks
every flow as Said, Ally, Jay and John. Should end "All 28 checks passed."
