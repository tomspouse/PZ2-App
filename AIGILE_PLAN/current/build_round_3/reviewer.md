<!-- AIGILE-RECORD
kind: reviewer
stage: build
round: 3
schema_version: 1.1.0
superseded_by: none
-->

1. **M1 — Existing databases never receive the required column.** [migrations/0003_booking_state_baseline.sql:10](/Users/toms/dev/PZ2/migrations/0003_booking_state_baseline.sql:10) adds `state_baseline` to an existing migration. `migrate.pending()` skips filenames already recorded, and HEAD contains no later migration. Databases that applied the previous 0003 therefore fail reconciliation at [ingest/store.py:109](/Users/toms/dev/PZ2/ingest/store.py:109) with `no such column: state_baseline`. The revised test deletes the migration ledger entry, masking this upgrade path.

   SCORE: id=M1 | severity=Material | likelihood=5 | evidence=traced | novelty=4

   No patch: a forward migration needs a backfill policy distinguishing legacy cancellation baselines from state already derived from imported events.

2. **M2 — Timestamp normalization discards timezone offsets.** [migrations/0003_booking_state_baseline.sql:15](/Users/toms/dev/PZ2/migrations/0003_booking_state_baseline.sql:15) truncates timestamps, while imported events are converted to UTC. A legacy cancellation at `2026-12-15T06:00:00-03:00` becomes `06:00:00`, although it occurred at `09:00:00` UTC. An older confirmation at `08:00:00` UTC then incorrectly reinstates the booking. Normalize each timestamp before taking the maximum.

   SCORE: id=M2 | severity=Material | likelihood=2 | evidence=traced | novelty=4

BEGIN_PATCH M2
--- a/migrations/0003_booking_state_baseline.sql
+++ b/migrations/0003_booking_state_baseline.sql
@@ -13,7 +13,7 @@
   state_at = (
-    SELECT CASE WHEN length(MAX(cm.date)) = 10 THEN MAX(cm.date) || ' 23:59:59'
-                ELSE substr(replace(MAX(cm.date), 'T', ' '), 1, 19) END
+    SELECT MAX(CASE WHEN length(cm.date) = 10 THEN cm.date || ' 23:59:59'
+                    ELSE datetime(cm.date) END)
     FROM message cm
     JOIN t_notifications cn ON cn.id = cm.t_notification_id
     WHERE cn.notification_type = 'Cancellation'
       AND cm.orig_txt LIKE '%' || bookings.confirmation_code || '%'),
END_PATCH

FILES_OPENED:
/Users/toms/dev/aigile/global/skills/ag/SKILL.md (outside the diff)
migrate.py (outside the diff)
ingest/store.py
dbbrowser.py (outside the diff)
tests/conftest.py
pytest.ini (outside the diff)
db.py (outside the diff)
schema_for_tests.sql (outside the diff)
migrations/0001_rooms_units_ingest.sql (outside the diff)
ingest/airbnb.py
migrations/0003_booking_state_baseline.sql
tests/test_ingest.py
VERDICT: REQUEST_CHANGES — The upgrade path breaks reconciliation, and offset timestamps can incorrectly reinstate cancelled bookings.
FILES_INSPECTED:
.aigile/manifests/f02147d74b2ef140713f9e79cfde7f20f1702961.json
AIGILE_DESIGN.md
AIGILE_PLAN/current/build_round_1/determination.md
AIGILE_PLAN/current/build_round_1/determination.superseded-1.md
AIGILE_PLAN/current/build_round_2/determination.md
AIGILE_PLAN/current/build_round_2/reviewer.md
README.md
ingest/airbnb.py
ingest/store.py
migrations/0003_booking_state_baseline.sql
tests/conftest.py
tests/test_ingest.py
migrate.py
dbbrowser.py
pytest.ini
db.py
schema_for_tests.sql
migrations/0001_rooms_units_ingest.sql
