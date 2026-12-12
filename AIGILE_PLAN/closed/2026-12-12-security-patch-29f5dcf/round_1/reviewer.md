<!-- AIGILE-RECORD
kind: reviewer
stage: plan
round: 1
schema_version: 1.1.0
superseded_by: none
-->

1. **Material — PRE-MORTEM: throttle keys do not match account lookup semantics**

   **Location:** “How it works,” §4, counter keyed by “lowercased name, remote addr.”

   Committed `app.py:get_user_by_name()` strips surrounding whitespace before lookup. The planned throttle only lowercases it. Requests for `John`, ` John`, and `John ` therefore authenticate against the same account but consume separate counters. Adding spaces permits continued password guessing beyond the stated limit.

   **Smallest plan change:** Require throttle identity normalization to match account lookup, and add a whitespace-variation acceptance case.

   SCORE: id=M1 | severity=Material | likelihood=4 | evidence=traced | novelty=4

2. **Material — PRE-MORTEM: historical invoice totals change when the price list changes**

   **Location:** “How it works,” §6: both invoice computation and the guest invoice list use the shared totals function.

   Committed `invoices.py:line_rows()` obtains the levy flag from the current price-list item. Submission stores the PDF and tax totals; `pricelist.py:save_item()` subsequently allows that flag to change. Recomputing guest-list totals through the same live join can therefore remove or add levy on an already submitted or approved invoice, while its stored PDF remains unchanged. Sharing the function does not establish the promised equality over time.

   **Smallest plan change:** Specify that submitted and approved invoice totals retain their submission-time tax treatment, and require a regression case that changes the price-list levy flag after submission.

   SCORE: id=M2 | severity=Material | likelihood=4 | evidence=traced | novelty=4

3. **Minor — FALSE ASSUMPTIONS / SCOPE BLINDSPOT: the seed’s declared schema cannot hold its promised data**

   **Location:** “How it works,” §10: build from `schema_for_tests.sql` plus migrations, including “a few bookings/messages”; scope excludes schema changes.

   Neither that schema nor any listed migration creates `bookings`, `message`, `msg_cat`, or `t_notifications`. Committed `test_dbbrowser.py` supplies those tables separately through fixture DDL. Following the seed recipe as written reaches missing-table errors when inserting the promised records. Supplying those definitions introduces schema work absent from the plan’s account of scope.

   **Smallest plan change:** Name the synthetic RMS schema source and explicitly include its creation in seed scope. Extend acceptance beyond `/login` to an authenticated home page showing the seeded booking/message data.

   SCORE: id=M3 | severity=Minor | likelihood=5 | evidence=traced | novelty=4

4. **Minor — FALSE ASSUMPTIONS: helper changes alone cannot make the existing suites pass**

   **Location:** “Integration,” first paragraph: existing tests change their login helpers and add a CSRF client wrapper.

   Committed `test_dbbrowser.py` has John create and complete “Order printer paper,” then requires Said’s undo to reopen it. Said is neither its creator nor completer and holds only Invoice Clerk. C9 must reject that request, directly contradicting the retained assertion. The suite also expects a tokenless anonymous POST to redirect, whereas the planned global CSRF hook rejects it with 400.

   **Smallest plan change:** Explicitly include revision of these behavioral expectations: unauthorized undo must preserve completion, authorized undo must succeed, and anonymous authorization checks must carry a valid CSRF token when testing the redirect.

   SCORE: id=M4 | severity=Minor | likelihood=5 | evidence=traced | novelty=3
