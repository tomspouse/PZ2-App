<!-- AIGILE-RECORD
kind: determination
stage: build
round: 2
schema_version: 1.1.0
superseded_by: none
-->

# Determination: security-patch build review, round 2 (verification of M1-M3 fixes)

**Reviewer:** Reviewer seat, codex-cli, openai gpt-6.1-sol. Verdict REQUEST_CHANGES, 1 finding. M2 and M3 fixes confirmed correct.

| ID | Sev | Finding | Disposition | Rationale |
|---|---|---|---|---|
| V1 | Material | The new `--db` option's credentials file beside the custom DB could overwrite an existing file or follow a symlink | Fixed | The `--db` option was removed outright rather than hardened: it had no consumer. seed_demo.py now writes only data/pz2_demo.sqlite3 and instance/demo_credentials.txt; tests assert there is no other target and that the build still works |

Classification: verification (a defect in this burst's own round-1 fix), not discovery. Same file as M1, so the option that carried both was deleted rather than patched a second time.
