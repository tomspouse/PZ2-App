<!-- AIGILE-RECORD
kind: reviewer
stage: build
round: 1
schema_version: 1.1.0
superseded_by: none
-->

1. **M1 — Material: demo rebuild can delete the application database.**  
   `seed_demo.py:155–160` takes its target from `PZ2_DB` and unlinks it with `--force`. An inherited application environment can therefore cause the documented demo rebuild to destroy real data. Keep the command’s target fixed to the demo database.

   SCORE: id=M1 | severity=Material | likelihood=4 | evidence=traced | novelty=4

BEGIN_PATCH M1
--- a/seed_demo.py
+++ b/seed_demo.py
@@ -154,3 +154,4 @@
 def main(argv: list[str]) -> int:
-    db_path = os.environ.get("PZ2_DB", DEFAULT_DB)
+    # Never inherit the application's database target for demo seeding.
+    db_path = DEFAULT_DB
     if os.path.exists(db_path):
END_PATCH

2. **M2 — Material: unauthenticated login attempts leak throttle memory indefinitely.**  
   `security.py:69–85` expires entries only when that same name/address pair returns. Requests using distinct nonexistent names permanently grow `_failures`; waiting 15 minutes does not reclaim them. Expire abandoned keys globally. The patch orders entries by their latest failure so cleanup remains incremental.

   SCORE: id=M2 | severity=Material | likelihood=3 | evidence=traced | novelty=4

BEGIN_PATCH M2
--- a/security.py
+++ b/security.py
@@ -4,6 +4,7 @@
 import hmac
 import secrets
 import threading
 import time
+from collections import OrderedDict
 
 from flask import abort, request, session
@@ -60,7 +61,7 @@
         self.window = window
         self.clock = clock
-        self._failures: dict[tuple[str, str], list[float]] = {}
+        self._failures: OrderedDict[tuple[str, str], list[float]] = OrderedDict()
         self._lock = threading.Lock()
 
     def _key(self, name: str, addr: str | None) -> tuple[str, str]:
         return normalise_login_name(name), addr or ""
@@ -69,5 +70,12 @@
     def _recent(self, key: tuple[str, str]) -> list[float]:
         cutoff = self.clock() - self.window
+        # Entries are ordered by their latest failure. Also expire names
+        # that are never used again.
+        while self._failures:
+            oldest = next(iter(self._failures))
+            if self._failures[oldest][-1] > cutoff:
+                break
+            self._failures.pop(oldest)
         recent = [t for t in self._failures.get(key, []) if t > cutoff]
         if recent:
             self._failures[key] = recent
@@ -84,3 +92,4 @@
             key = self._key(name, addr)
             self._failures[key] = self._recent(key) + [self.clock()]
+            self._failures.move_to_end(key)
 
END_PATCH

3. **M3 — Minor: passwordless accounts remain enumerable and bypass failure counting.**  
   `app.py:141–144` returns a distinct “account has no password” message and skips `record_failure()`. Anonymous callers can identify these accounts without reaching the throttle. Use the generic failure path; the login page already explains first-password setup.

   SCORE: id=M3 | severity=Minor | likelihood=4 | evidence=traced | novelty=3

BEGIN_PATCH M3
--- a/app.py
+++ b/app.py
@@ -140,6 +140,4 @@
         user = get_user_by_name(name)
-        if user is not None and user["password_hash"] is None:
-            flash("Your account has no password yet. Ask the Sysadmin to set one.")
-        elif user is not None and check_password_hash(user["password_hash"],
-                                                      password):
+        if (user is not None and user["password_hash"] is not None
+                and check_password_hash(user["password_hash"], password)):
             security.login_throttle.clear(name, addr)
END_PATCH

FILES_OPENED:
invoices.py
db.py (outside the diff)
schema_for_tests.sql (outside the diff)
migration_phase3.sql (outside the diff)
VERDICT: REQUEST_CHANGES — address the destructive demo target and persistent throttle-memory leak.
FILES_INSPECTED:
.aigile/manifests/29f5dcfa7e5c60052cbffd7dc38b06695460003c.json
.aigile/test-suites.tsv
.claude/launch.json
.gitignore
AIGILE_DESIGN.md
AIGILE_PLAN/current/artefact/plan.html
AIGILE_PLAN/current/feedback-review-build.md
AIGILE_PLAN/current/feedback-review-plan.md
AIGILE_PLAN/current/feedback.md
AIGILE_PLAN/current/iteration.md
AIGILE_PLAN/current/plan.md
AIGILE_PLAN/current/probe_round_1/reviewer.md
AIGILE_PLAN/current/round_0/plan.md
AIGILE_PLAN/current/round_1/determination.md
AIGILE_PLAN/current/round_1/plan.md
AIGILE_PLAN/current/round_1/reviewer.md
AIGILE_PLAN/current/session-binding-06606c508b816cbb.md
AIGILE_STATUS.md
CHANGELOG.md
CLAUDE.md
README.md
app.py
fx.py
guests.py
invoices.py
manage.py
pytest.ini
requirements-dev.txt
requirements.txt
schema_demo_rms.sql
security.py
seed_demo.py
tax.py
templates/approvals.html
templates/base.html
templates/db_sql.html
templates/guest_form.html
templates/guest_related.html
templates/home.html
templates/invoice_form.html
templates/invoice_guest_search.html
templates/invoice_lines.html
templates/invoice_price_search.html
templates/login.html
templates/price_form.html
templates/set_password.html
tests/conftest.py
tests/test_dbbrowser.py
tests/test_phase2_regression.py
tests/test_phase3.py
tests/test_security.py
tests/testkit.py
todos.py
wsgi.py
db.py
schema_for_tests.sql
migration_phase3.sql
