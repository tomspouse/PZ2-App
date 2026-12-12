---
project: PZ2 IMS (Pumzika-Tu) - Tom's fork
created: 2026-12-12
source: existing CLAUDE.md, README_PHASE3.md, CHANGELOG.md; verbal - 2026-12-12
---

# AIGILE_CHARTER.md

## Vision

<!-- Updated when direction shifts. Track changes with dates. -->

- [2026-12-12] PZ2 IMS is the Invoice Management System of PzApp, the business system of Pumzika-Tu, a 4-room guest house in Shimba Hills, Kwale County, Kenya, let mainly through Airbnb. It records guests, keeps a multi-currency price list, raises invoices that the Duty Director approves before they are entered in KRA eTIMS, and lets the owner look inside the business database without Terminal. The wider PzApp adds RMS (Airbnb guest messages) and a future EMS (expenditure). source: adopted from existing CLAUDE.md
- [2026-12-12] This repo is Tom's fork of John's IMS: patched for security, rebuilt under AI-gile, run locally on Tom's Mac for testing, then deployed to Railway as a demo for John. source: verbal - 2026-12-12

## Hard Specs

<!-- Fixed. Changes require explicit Orchestrator confirmation.    -->
<!-- Format: - [date added] spec - [reason if changed from prior]  -->

- [2026-12-12] Python Flask, SQLite, server-rendered Jinja templates; dependencies flask and fpdf2. source: adopted from existing CLAUDE.md
- [2026-12-12] The app issues pro-forma invoices only, marked NOT A TAX INVOICE; the official invoice comes from KRA eTIMS and its number, recorded at approval, is unique. source: adopted from existing CLAUDE.md
- [2026-12-12] KES is the official currency; other currencies convert from the KES list price at the invoice rate, rounded up (INR to the next 10). source: adopted from existing CLAUDE.md
- [2026-12-12] 2% tourism levy on levy-marked lines; VAT per line tax type. source: adopted from existing CLAUDE.md
- [2026-12-12] Every screen is role-gated; one Duty Director approves invoices. source: adopted from existing CLAUDE.md
- [2026-12-12] The database browser is read-only and never shows password hashes; Ask in English sends schema only, never data rows. source: adopted from existing CLAUDE.md
- [2026-12-12] The GitHub repo tomspouse/PZ2-App is public by Orchestrator decision. source: verbal - 2026-12-12

## Constraints

<!-- Fixed unless explicitly revised by Orchestrator.             -->
<!-- Format: - [date] constraint                                   -->

- [2026-12-12] John (owner) is non-technical; Tom is the Orchestrator for this fork. Ben and Said work on John's original copy. source: adopted from existing CLAUDE.md
- [2026-12-12] Runs locally on Tom's Mac for testing until the Railway account is set up; Railway hosts the demo after that. source: verbal - 2026-12-12
- [2026-12-12] This fork holds synthetic data only - never John's real guest, booking or message data. source: verbal - 2026-12-12
- [2026-12-12] Every schema change ships as a migration file tested on a copy first. source: adopted from existing CLAUDE.md
- [2026-12-12] Must keep working when the internet drops: exchange rates fall back to stored rates; typed SQL works without Claude. source: adopted from existing CLAUDE.md

## Objectives

<!-- Living. Add, refine, or mark complete.                       -->
<!-- Format: - [ ] item  or  - [x] [date] item                   -->

- [x] [2026-12-12] Phases 1-3: login, roles, guests, price list, invoice lifecycle. source: adopted from existing CLAUDE.md
- [x] [2026-12-12] Database browser, Ask in English, Home Screen task list. source: adopted from existing CLAUDE.md
- [x] [2026-12-12] Patch all security findings from the 2026-12-12 adoption review. source: verbal - 2026-12-12
- [x] [2026-12-12] Run the fork locally with synthetic demo data for testing. source: verbal - 2026-12-12
- [ ] Deploy to Railway for John once the Railway account is set up. source: verbal - 2026-12-12
- [ ] Rebuild under AI-gile (scope set in a later burst). source: verbal - 2026-12-12
- [ ] Reports section. source: adopted from existing CLAUDE.md
- [ ] User admin section. source: adopted from existing CLAUDE.md
- [ ] Guest messages window wired to the message table. source: adopted from existing CLAUDE.md

## Discovered Capabilities

<!-- Promoted from HISTORY learnings via probe gate.              -->
<!-- Format: - [date] insight - burst: <name>                     -->

## Challenged Decisions

<!-- Design decisions that survived the `Reviewer`-seat           -->
<!-- adversarial review.                                          -->
<!-- Records what was challenged, the counter-argument, and the   -->
<!-- Orchestrator's ruling. Prevents relitigating settled calls.  -->
<!-- Format: - [date] decision - challenge: <summary>             -->
<!--           ruling: <accepted/rejected/modified> - <rationale> -->

## Deferred

<!-- Parked with intent. A trigger is mandatory - no trigger      -->
<!-- means graveyard, not deferred. Remove when trigger is met    -->
<!-- and item moves to Objectives, or kill explicitly.            -->
<!-- Format: - [date] item - trigger: <condition>                 -->

## Under Consideration

<!-- Candidates, not commitments. A "needs:" is mandatory -       -->
<!-- what information or spike resolves the question.             -->
<!-- Outcomes: -> Objectives, -> Deferred, or explicitly killed.  -->
<!-- Format: - [date] item - needs: <what>                        -->

## Success Criteria

<!-- Evolving. Early criteria may be replaced as scope grows.     -->
<!-- Format: - [date] criterion                                   -->

- [2026-12-12] All test suites pass, offline. source: adopted from existing CLAUDE.md
- [2026-12-12] Every approved invoice has a unique eTIMS number and a stored PDF. source: adopted from existing CLAUDE.md
- [2026-12-12] No screen can show a password hash or change data from /db. source: adopted from existing CLAUDE.md
- [2026-12-12] John can log in to the demo and walk the invoice flow end to end. source: verbal - 2026-12-12
