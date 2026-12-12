<!-- AIGILE-RECORD
kind: determination
stage: build
round: 3
schema_version: 1.1.0
superseded_by: none
-->

# Determination: security-patch build review, round 3 (verification of the V1 fix)

**Reviewer:** Reviewer seat, codex-cli, openai gpt-6.1-sol. Verdict REQUEST_CHANGES, 1 finding. V1 confirmed resolved.

| ID | Sev | Finding | Disposition | Rationale |
|---|---|---|---|---|
| M1 | Material | After `--db` was removed, `--db <path> --force` silently fell through and rebuilt the default demo DB | Fixed | Reviewer's patch applied: any argument other than `--force` is refused (exit 2) before either output is touched. The test now calls `main()` for every argument shape (none, existing DB, removed `--db`, typo, `--force`) and asserts exit code and that refused calls touch nothing |

Round economics: rounds 1-3 each found a defect in `seed_demo.py` argument handling, the same class. Treated as structural: argument handling is now one enumerated rule (only `--force`), and the test is a full input-shape matrix rather than another point fix. A further round is for gate coverage of this diff only.
