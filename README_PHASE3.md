# Pumzika-Tu IMS — Phase 3

Everything from Phases 1-2 plus the full invoice lifecycle:
generation, lines entry, drafts, submission with a pro-forma PDF,
and the Approvals screen for the Duty Director.

## The invoice flow

1. **New invoice** (Home Screen; Invoice Clerk, Director, Duty Director,
   Sysadmin): type a guest name and Find opens the Guest Search Window
   with Select buttons (and the Msgs/Invs/Notes history buttons), or
   "+ Add new guest" creates one and returns with it selected. Selecting
   a guest starts a draft in the guest's preferred currency (KES if none),
   snapshotting their KRA PIN and the day's exchange rate.
2. **Add / edit lines**: type a Menuref + quantity (case-insensitive), or
   Find to search the price list by name/description and Select from
   there. Prices come from the KES list price, converted at the invoice's
   rate. A negative quantity makes a discount line (e.g. Courtesy
   Discount). Totals show net, 2% tourism levy on levy-marked lines, VAT
   per line tax code (0 while everything is no_vat), and the grand total.
3. **SUBMIT** generates the pro-forma PDF (clearly marked NOT A TAX
   INVOICE), stores it on the invoice, marks it submitted, and - if SMTP
   is configured in config.py - emails it to the Duty Director.
   **SAVE** keeps a draft; **CONTINUE INVOICE** on the Home Screen lists
   a clerk's drafts. **CANCEL** deletes the draft and its lines.
4. **Approvals** (Duty Director, Director, Sysadmin): each submitted
   invoice shows with its PDF; the approver enters it into KRA eTIMS by
   hand, records the eTIMS invoice number here, and can upload the
   official eTIMS PDF, which replaces the pro-forma as the stored
   document. Duplicate numbers are refused.

## Setting up

1. Run the migration ONCE on the master database:

       sqlite3 ~/IMS_dev/data/pz2_ims.sqlite3 < migration_phase3.sql

   It adds the Duty Director role, the invoice document/status/fx
   columns, currency rate caching, and rebuilds invoice_lines to accept
   the revision-B unit codes (historic rows are converted and preserved;
   the final PRAGMA foreign_key_check should print nothing).

2. Assign the Duty Director (there should only ever be one) - e.g.:

       INSERT INTO link_user_role (user_id, role_id)
       SELECT 1, id FROM role WHERE description = 'Duty Director';

   With none assigned, approvals fall back to all Directors.

3. Fill in the business details in **config.py** (name, address, phone,
   email, KRA PIN) - they print on every pro-forma. SMTP is optional;
   leave host empty to rely on the Approvals screen alone.

4. New Python dependency: **fpdf2** (for the PDFs). In the venv:

       pip install -r requirements.txt

5. Exchange rates: fetched live (open.er-api.com) when the server has
   internet, cached per-currency in the database, and the cache is the
   fallback offline. You can hand-set a fallback:

       UPDATE currency SET last_rate = 0.0055 WHERE code = 'GBP';

   (last_rate is units of that currency per 1 KES.) An invoice always
   records the rate and source it used.

## Phase 3b — multi-currency pricing (John's assessment changes)

Run the additional migration ONCE, after migration_phase3.sql:

    sqlite3 ~/IMS_dev/data/pz2_ims.sqlite3 < migration_phase3b.sql

What changed:
- The currency table now carries name, symbol, position (£10 vs 1,200/-),
  a one-letter CID, and XchRte (KES per unit) - the always-available
  fallback rate, refreshed automatically when the internet allows.
- Price-list items each have their own currency and price (whole numbers,
  no decimals) plus an automatic KES price - the official figure for
  eTIMS. Menurefs now start with the currency letter (existing ones were
  prefixed K, Accommodation items U with prices converted to USD at
  129.51, rounded up) and may be 3-10 characters.
- The entry screen gains Currency, a live KES-price display, and a
  Duplicate button that copies an item into another currency (converted
  from the KES price, rounded up to the next unit - next 10 for INR).
  Category now drives the default unit of measure and tourism levy
  (units extended with NTE, C62, DAY).
- Invoices: the currency can be changed on the invoice with a pulldown
  (lines re-quote automatically). An item invoiced in its own currency
  keeps its QUOTED price ($100 stays $100); otherwise the KES price
  converts at the day's rate, rounded up. Amounts display per the
  currency table (£76, 13,000/-). Non-KES invoices also show the
  Official KES total for eTIMS, which the pro-forma PDF carries too.
- The Guest Edit screen gains an INVOICE button that starts an invoice
  for that guest directly.
- Tourism levy flags were reset by category (N for Transport, Guest
  shopping, Courtesy Discount, Sundry and category 10; Y otherwise).

## Self-tests

    python3 test_phase3.py             # invoice lifecycle (24 checks)
    python3 test_phase2_regression.py  # phases 1-2 still intact (40 checks)

Both build throwaway databases; the real one is never touched.

