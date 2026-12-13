<!-- AIGILE-RECORD
kind: reviewer
stage: build
round: 6
schema_version: 1.1.0
superseded_by: none
-->

1. **M1 — The replacement breaks SQL inside block comments** (`migrate.py:47`). The regex also matches lines inside multiline comments. With an existing `t.y`, this previously harmless input:
   ```sql
   /*
   ALTER TABLE t ADD COLUMN IF NOT EXISTS y INTEGER;
   */
   ```
   gains an inner `/* skipped … */`. SQLite ends the comment at that first `*/`, leaving the original closing delimiter as invalid SQL and aborting the migration. Replacing skipped statements with `;` preserves both comments and subsequent same-line statements.

   SCORE: id=M1 | severity=Minor | likelihood=2 | evidence=traced | novelty=4

BEGIN_PATCH M1
--- a/migrate.py
+++ b/migrate.py
@@ -44,6 +44,6 @@
         existing = {r[1].lower() for r in conn.execute(
             "SELECT * FROM pragma_table_info(?)", (table,))}
         if column.lower() in existing:
-            return f"/* skipped: {table}.{column} already exists */"
+            return ";"
         return f"ALTER TABLE {table} ADD COLUMN {column}{rest};"
     return ADD_COLUMN_IF_NOT_EXISTS.sub(replace, body)
END_PATCH

FILES_OPENED:
/Users/toms/dev/aigile/global/skills/ag/SKILL.md (outside the diff)
migrate.py
tests/test_migrations.py
VERDICT: PASS_WITH_FINDINGS — One nonblocking migration-rewrite regression.
FILES_INSPECTED:
.aigile/manifests/f02147d74b2ef140713f9e79cfde7f20f1702961.json
AIGILE_PLAN/current/artefact/plan.html
AIGILE_PLAN/current/build_round_5/determination.md
AIGILE_PLAN/current/build_round_5/reviewer.md
AIGILE_STATUS.md
migrate.py
tests/test_migrations.py
