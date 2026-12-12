<!-- AIGILE-RECORD
kind: reviewer
stage: build
round: 3
schema_version: 1.1.0
superseded_by: none
-->

1. **M1 — Material: removed `--db` silently redirects destructive calls to the default database.** At `seed_demo.py:163–169`, passing `--db /other.sqlite3 --force` now deletes and rebuilds `data/pz2_demo.sqlite3`, then truncates `instance/demo_credentials.txt`. Previously, it targeted the supplied path and refused existing files. Reject unsupported arguments before touching either output. The replacement tests never call `main()`, so they miss this regression.

SCORE: id=M1 | severity=Material | likelihood=3 | evidence=traced | novelty=4

BEGIN_PATCH M1
--- a/seed_demo.py
+++ b/seed_demo.py
@@ -160,6 +160,9 @@
 def main(argv: list[str]) -> int:
     # Never inherit the application's database target (PZ2_DB) here.
+    if any(arg != "--force" for arg in argv[1:]):
+        print("Only --force is supported.")
+        return 2
     db_path = DEFAULT_DB
     if os.path.exists(db_path):
         if "--force" not in argv:
             print(f"{db_path} already exists. Use --force to rebuild it.")
END_PATCH

V1’s custom-sidecar overwrite path is removed. No code was executed.

FILES_OPENED:
seed_demo.py
tests/test_security.py
VERDICT: REQUEST_CHANGES Removed-option calls can unexpectedly overwrite the default demo outputs.
FILES_INSPECTED:
.aigile/manifests/29f5dcfa7e5c60052cbffd7dc38b06695460003c.json
AIGILE_PLAN/current/build_round_2/determination.md
AIGILE_PLAN/current/build_round_2/reviewer.md
CHANGELOG.md
seed_demo.py
tests/test_security.py
