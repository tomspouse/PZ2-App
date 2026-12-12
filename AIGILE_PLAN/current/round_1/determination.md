<!-- AIGILE-RECORD
kind: determination
stage: plan
round: 1
schema_version: 1.1.0
superseded_by: none
-->

# Determination: security-patch plan, round 1

**Reviewer:** Reviewer seat, codex-cli, openai gpt-6.1-sol (route_token c331fb3fa8db62369c51ea39d9858db719f93b19dc6780ea6bdd0340465a95d0)

| ID | Sev | Finding | Disposition | Rationale |
|---|---|---|---|---|
| M1 | Material | Throttle key lowercases but lookup also strips whitespace, so padded names bypass the limit | Accepted | Key normalisation now matches get_user_by_name; whitespace-variant test added |
| M2 | Material | Shared live totals would change historic invoice totals if a price-list levy flag changes | Accepted | Submitted/approved totals use line snapshots plus stored tax totals; drafts recompute; regression test added |
| M3 | Minor | Seed recipe lacks the RMS tables it promises to fill | Accepted | Demo-only schema_demo_rms.sql added to scope; acceptance extended to an authenticated home page |
| M4 | Minor | Existing test expectations contradict C9 and the CSRF hook | Accepted | Test expectations revised explicitly in the plan |

Reviewer's own specified fixes applied to plan text; no further round.
