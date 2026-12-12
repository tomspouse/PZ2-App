<!-- AIGILE-RECORD
kind: determination
stage: build
round: 1
schema_version: 1.1.0
superseded_by: none
-->

# Determination: security-patch build review, round 1

**Reviewer:** Reviewer seat, codex-cli, openai gpt-6.1-sol. Verdict REQUEST_CHANGES, 3 findings.

| ID | Sev | Finding | Disposition | Rationale |
|---|---|---|---|---|
| M1 | Material | `seed_demo.py --force` honoured PZ2_DB, so an inherited app environment could delete the real database | Fixed | PZ2_DB ignored; explicit `--db` writes only a new file; demo credentials for `--db` go beside that DB; tests added |
| M2 | Material | Throttle kept entries for names never retried, so made-up names grew memory forever | Fixed | Reviewer's OrderedDict expiry applied; test shows 50 abandoned names forgotten after the window |
| M3 | Minor | No-password accounts got a distinct message and skipped failure counting | Fixed | Reviewer's patch applied; same generic message and counted as a failure; test updated |
