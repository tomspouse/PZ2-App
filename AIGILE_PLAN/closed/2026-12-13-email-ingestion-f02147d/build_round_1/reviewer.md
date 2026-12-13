<!-- AIGILE-RECORD
kind: reviewer
stage: build
round: 1
schema_version: 1.1.0
superseded_by: none
-->

1. **M1 — Forged sender headers can alter bookings.** [ingest/airbnb.py:171](/Users/toms/dev/PZ2/ingest/airbnb.py:171) trusts the address in `From`; no authentication result is checked before confirmations and cancellations change reservation state. A forged Airbnb sender reaching the mailbox can create or cancel bookings.

   SCORE: id=M1 | severity=Material | likelihood=3 | evidence=traced | novelty=4

   No patch: establishing trusted mailbox authentication evidence requires a source-level design decision.

2. **M2 — Import can reinstate migrated cancellations.** [ingest/store.py:90](/Users/toms/dev/PZ2/ingest/store.py:90) discards legacy messages without `raw_source`. Migration 0001 backfills their cancellations into `bookings.status`, but importing an older confirmation subsequently overwrites that status with `confirmed`, ignoring the existing cancellation evidence.

   SCORE: id=M2 | severity=Material | likelihood=4 | evidence=traced | novelty=5

   No patch: reconciliation needs a defined migration baseline or converted legacy events; preserving every existing cancellation unconditionally would prevent legitimate later confirmations.

3. **M3 — Failed reconciliation is not retried.** [ingest/__init__.py:64](/Users/toms/dev/PZ2/ingest/__init__.py:64) skips duplicate messages before adding their codes. Messages commit before reconciliation, so a reconciliation failure leaves durable unresolved events that subsequent imports skip. The watcher also remembers their UIDs. A later empty poll can report success while those bookings remain missing or stale.

   SCORE: id=M3 | severity=Material | likelihood=4 | evidence=traced | novelty=4

BEGIN_PATCH M3
--- a/ingest/__init__.py
+++ b/ingest/__init__.py
@@ -78,6 +78,13 @@
     res.skipped = int(getattr(source, "skipped", 0) or 0)
     res.seen += res.skipped
     try:
+        rows = conn.execute(
+            "SELECT raw_source FROM message WHERE parse_state = 'unresolved'"
+        ).fetchall()
+        for (raw,) in rows:
+            ev = store.event_from_raw(raw)
+            if ev and ev.kind != "unrecognised" and ev.confirmation_code:
+                codes.add(ev.confirmation_code)
         store.reconcile(conn, codes)
         store.link_orphans(conn)
         res.unresolved = store.count_unresolved(conn, new_ids, codes)
END_PATCH

4. **M4 — Failed FETCH responses silently lose mail.** [ingest/sources.py:119](/Users/toms/dev/PZ2/ingest/sources.py:119) adds the UID to `_seen` even when FETCH returns `NO`, `BAD`, or no message body. The run reports success and the watcher never retries that message until restart.

   SCORE: id=M4 | severity=Material | likelihood=3 | evidence=traced | novelty=4

BEGIN_PATCH M4
--- a/ingest/sources.py
+++ b/ingest/sources.py
@@ -119,7 +119,10 @@
                 typ, parts = conn.uid("FETCH", uid, "(BODY.PEEK[])")
-                if typ == "OK" and parts and isinstance(parts[0], tuple):
-                    yield parts[0][1]
+                if (typ != "OK" or not parts
+                        or not isinstance(parts[0], tuple)
+                        or not isinstance(parts[0][1], bytes)):
+                    raise imaplib.IMAP4.error(f"cannot fetch UID {uid!r}")
+                yield parts[0][1]
                 self._seen.add(uid)  # only after the caller has consumed it
         finally:
             try:
                 conn.logout()
END_PATCH

5. **M5 — Code-less message links depend on delivery order.** [ingest/store.py:164](/Users/toms/dev/PZ2/ingest/store.py:164) examines only unresolved messages. Import booking A, its matching code-less message, then an equally matching booking B: the message remains linked to A. Import everything together and it stays unresolved. Booking alterations can likewise leave an obsolete link exposing correspondence under the wrong guest.

   SCORE: id=M5 | severity=Material | likelihood=3 | evidence=traced | novelty=5

BEGIN_PATCH M5
--- a/ingest/store.py
+++ b/ingest/store.py
@@ -164,3 +164,3 @@
     rows = conn.execute("SELECT id, raw_source FROM message "
-                        "WHERE parse_state = 'unresolved'").fetchall()
+                        "WHERE parse_state IN ('unresolved', 'linked')").fetchall()
     for mid, raw in rows:
@@ -178,5 +178,9 @@
         if len(hits) == 1:
             conn.execute("UPDATE message SET booking_id = ?, guest_id = ?, "
                          "parse_state = 'linked' WHERE id = ?",
                          (hits[0][0], hits[0][1], mid))
+        else:
+            conn.execute("UPDATE message SET booking_id = NULL, guest_id = NULL, "
+                         "parse_state = 'unresolved' WHERE id = ?",
+                         (mid,))
     conn.commit()
END_PATCH

6. **M6 — An incomplete confirmation aborts reconciliation for every touched booking.** [ingest/store.py:138](/Users/toms/dev/PZ2/ingest/store.py:138) generates `UPDATE bookings SET  WHERE id = ?` when a recognised confirmation/change contains a code but no parsed booking fields or listing. One such email rolls back the whole reconciliation transaction, including unrelated valid bookings.

   SCORE: id=M6 | severity=Material | likelihood=3 | evidence=traced | novelty=4

BEGIN_PATCH M6
--- a/ingest/store.py
+++ b/ingest/store.py
@@ -136,6 +136,7 @@
         if not merged.get("listing_name"):
             keep.pop("unit_id"), keep.pop("suite")
-        sets = ", ".join(f"{k} = ?" for k in keep)
-        conn.execute(f"UPDATE bookings SET {sets} WHERE id = ?",
-                     (*keep.values(), booking_id))
+        if keep:
+            sets = ", ".join(f"{k} = ?" for k in keep)
+            conn.execute(f"UPDATE bookings SET {sets} WHERE id = ?",
+                         (*keep.values(), booking_id))
     if booking_id is not None and statuses:
END_PATCH

7. **M7 — Guest name and booking date also depend on delivery order.** [ingest/store.py:125](/Users/toms/dev/PZ2/ingest/store.py:125) writes both only when creating the booking. Import a later alteration first, then the original confirmation: `booking_date` remains the alteration date. If the alteration corrects the guest name, forward and reversed imports retain different names; `reprocess --all` repairs neither.

   SCORE: id=M7 | severity=Minor | likelihood=4 | evidence=traced | novelty=4

   No patch: define how reconciled names and booking dates supersede manually maintained legacy records, particularly shared guest rows.

8. **M8 — Explicit cross-year ranges produce reversed stays.** [ingest/airbnb.py:89](/Users/toms/dev/PZ2/ingest/airbnb.py:89) parses `Dec 30 - Jan 2, 2027` as December 2027 through January 2027. The rollover correction runs only when neither year is explicit, breaking code-less message matching for this valid range.

   SCORE: id=M8 | severity=Minor | likelihood=4 | evidence=traced | novelty=4

BEGIN_PATCH M8
--- a/ingest/airbnb.py
+++ b/ingest/airbnb.py
@@ -91,5 +91,10 @@
     y2 = int(m["y2"] or m["y1"] or default_year)
     m1, m2 = _month(m["m1"]), _month(m["m2"] or m["m1"])
+    if (m2, int(m["d2"])) < (m1, int(m["d1"])):
+        if m["y2"] and not m["y1"]:
+            y1 -= 1
+        elif m["y1"] and not m["y2"]:
+            y2 += 1
     try:
         a = datetime(y1, m1, int(m["d1"]))
         b = datetime(y2, m2, int(m["d2"]))
END_PATCH

FILES_OPENED:
todos.py
tests/fixtures/airbnb/17_malformed.eml
ingest/store.py
VERDICT: REQUEST_CHANGES — Booking-state corruption, missed retries, and unauthenticated state changes are blocking.
FILES_INSPECTED:
.aigile/test-suites.tsv
.claude/launch.json
AIGILE_DESIGN.md
CHANGELOG.md
README.md
app.py
board.py
dbbrowser.py
guests.py
ingest/__init__.py
ingest/__main__.py
ingest/airbnb.py
ingest/sources.py
ingest/store.py
mail_import.py
manage.py
migrate.py
migrations/0001_rooms_units_ingest.sql
migrations/0002_wallboard_role.sql
nl2sql.py
schema_demo_rms.sql
seed_demo.py
templates/board.html
templates/guest_related.html
templates/mail_import.html
tests/fixtures/airbnb/01_confirmed_amina.eml
tests/fixtures/airbnb/02_altered_amina.eml
tests/fixtures/airbnb/03_confirmed_ben.eml
tests/fixtures/airbnb/04_cancelled_ben.eml
tests/fixtures/airbnb/05_rebooked_ben.eml
tests/fixtures/airbnb/06_confirmed_cara.eml
tests/fixtures/airbnb/07_cancelled_cara.eml
tests/fixtures/airbnb/08_confirmed_amina_namesake.eml
tests/fixtures/airbnb/09_message_with_code.eml
tests/fixtures/airbnb/10_message_by_name.eml
tests/fixtures/airbnb/11_message_nomatch.eml
tests/fixtures/airbnb/12_confirmed_unmatched_listing.eml
tests/fixtures/airbnb/13_unknown_type.eml
tests/fixtures/airbnb/14_payout.eml
tests/fixtures/airbnb/15_not_airbnb.eml
tests/fixtures/airbnb/16_no_message_id.eml
tests/fixtures/airbnb/17_malformed.eml
tests/test_board.py
tests/test_dbbrowser.py
tests/test_ingest.py
tests/test_migrations.py
tests/test_phase2_regression.py
tests/test_security.py
todos.py
