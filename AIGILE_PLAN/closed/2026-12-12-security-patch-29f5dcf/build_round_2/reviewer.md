<!-- AIGILE-RECORD
kind: reviewer
stage: build
round: 2
schema_version: 1.1.0
superseded_by: none
-->

1. **V1 — Material: `--db` can overwrite an existing credentials file.** `seed_demo.py:179–180` checks only the database path, then opens its credentials sidecar with `O_TRUNC`. A new database path with an existing `.credentials.txt` sidecar silently destroys that file without `--force`. A symlink is followed; an existing world-readable file also retains its permissions, exposing the generated passwords. Reserve the custom credentials file exclusively before building the database.

SCORE: id=V1 | severity=Material | likelihood=3 | evidence=traced | novelty=4

BEGIN_PATCH V1
--- a/seed_demo.py
+++ b/seed_demo.py
@@ -177,8 +177,14 @@
-    passwords = build(db_path)
-    os.makedirs(os.path.dirname(CREDENTIALS), exist_ok=True)  # instance/
     creds = CREDENTIALS if db_path == DEFAULT_DB else db_path + ".credentials.txt"
-    fd = os.open(creds, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
+    os.makedirs(os.path.dirname(creds), exist_ok=True)
+    flags = os.O_WRONLY | os.O_CREAT
+    flags |= os.O_TRUNC if db_path == DEFAULT_DB else os.O_EXCL
+    try:
+        fd = os.open(creds, flags, 0o600)
+    except FileExistsError:
+        print(f"{creds} already exists. Refusing to overwrite credentials.")
+        return 1
     with os.fdopen(fd, "w") as f:
+        passwords = build(db_path)
         f.write("PZ2 demo logins (made-up data only)\n\n")
         for name, _, roles in USERS:
             f.write(f"{name:<8} {passwords[name]:<16} {', '.join(roles)}\n")
END_PATCH

M2 correctly expires abandoned keys while preserving ordering. M3 correctly uses the generic message and records failures. No findings on those fixes.

FILES_OPENED:
security.py
seed_demo.py
app.py
VERDICT: REQUEST_CHANGES New custom credentials output can overwrite existing files or expose passwords.
FILES_INSPECTED:
.aigile/manifests/29f5dcfa7e5c60052cbffd7dc38b06695460003c.json
AIGILE_PLAN/current/build_round_1/determination.md
AIGILE_PLAN/current/build_round_1/reviewer.md
CHANGELOG.md
app.py
security.py
seed_demo.py
tests/test_security.py
