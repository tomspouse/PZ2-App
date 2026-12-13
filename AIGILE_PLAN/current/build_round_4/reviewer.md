<!-- AIGILE-RECORD
kind: reviewer
stage: build
round: 4
schema_version: 1.1.0
superseded_by: none
-->

1. **M1 — Upgrading from the reviewed base fails.** [migrations/0004_booking_state_baseline_flag.sql:13](/Users/toms/dev/PZ2/migrations/0004_booking_state_baseline_flag.sql:13) unconditionally adds `state_baseline`, but 0003 at `2595334` already added it. Reverting 0003 does not undo applied schema changes. `migrate.apply()` consequently raises `duplicate column name: state_baseline`, rolls back 0004, and fails again on every retry. The upgrade tests explicitly drop the column, masking this path. Guard the addition while still executing the backfill.

   SCORE: id=M1 | severity=Material | likelihood=4 | evidence=traced | novelty=4

BEGIN_PATCH M1
--- a/migrate.py
+++ b/migrate.py
@@ -38,6 +38,12 @@
     for name in pending(conn, directory):
         with open(os.path.join(directory, name), encoding="utf-8") as f:
             body = f.read()
+        if name == "0004_booking_state_baseline_flag.sql":
+            columns = {r[1] for r in conn.execute("PRAGMA table_info(bookings)")}
+            if "state_baseline" in columns:
+                body = body.replace(
+                    "ALTER TABLE bookings ADD COLUMN state_baseline INTEGER NOT NULL DEFAULT 0;",
+                    "", 1)
         escaped = name.replace("'", "''")
         script = (f"BEGIN;\n{body}\n;"
                   f"INSERT INTO schema_migrations (name) VALUES ('{escaped}');\n"
END_PATCH

FILES_OPENED:
/Users/toms/dev/aigile/global/skills/ag/SKILL.md (outside the diff)
ingest/store.py (outside the diff)
migrate.py (outside the diff)
migrations/0001_rooms_units_ingest.sql (outside the diff)
dbbrowser.py (outside the diff)
tests/test_ingest.py
migrations/0004_booking_state_baseline_flag.sql
VERDICT: REQUEST_CHANGES — Migration 0004 breaks upgrades from databases migrated at the supplied base revision.
FILES_INSPECTED:
.aigile/manifests/f02147d74b2ef140713f9e79cfde7f20f1702961.json
AIGILE_DESIGN.md
AIGILE_PLAN/current/build_round_3/determination.md
AIGILE_PLAN/current/build_round_3/reviewer.md
README.md
migrations/0003_booking_state_baseline.sql
migrations/0004_booking_state_baseline_flag.sql
tests/test_ingest.py
migrate.py
ingest/store.py
migrations/0001_rooms_units_ingest.sql
dbbrowser.py
/Users/toms/.codex/skills/ag/SKILL.md
