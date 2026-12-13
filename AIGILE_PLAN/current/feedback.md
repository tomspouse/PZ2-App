<!-- AIGILE-RECORD
kind: feedback
stage: plan
round: none
schema_version: 1.1.0
superseded_by: none
-->

# Orchestrator redirects: email-ingestion

<!-- routine: 2026-12-12T19:51:07.318Z -->
<!-- routine: 2026-12-12T20:08:15.990Z -->
<!-- routine: 2026-12-12T20:08:33.257Z -->

## 2026-12-13T00:17:29.487Z | round_1 | strategic

Rethink the design: ingest from an Airbnb API if possible, otherwise from Airbnb emails in a hosted mailbox the server reads directly; John's laptop process will not survive.
The burst became a server-side intake behind a swappable source interface, replacing the laptop route.

## 2026-12-13T00:19:04.433Z | round_1 | strategic

Email is the interim route; a channel manager is the production route, later.
The plan designed the source interface so the channel manager can replace mail without touching reconciliation.

## 2026-12-13T00:20:58Z | round_1 | tactical

Get a historic data set from John's inbox, but keep asks of John (80+) minimal.
Plan ruling D2: synthetic fixtures now, private calibration later; John asked for as little as possible.

<!-- routine: 2026-12-13T00:24:57Z -->
<!-- routine: 2026-12-13T00:25:20Z -->

## 2026-12-13T00:28:20Z | round_1 | strategic

Add a kitchen wallboard on the Linux box showing everything happening in the residence.
The board stream (/board, Wallboard role, kiosk login) entered the burst.

## 2026-12-13T00:30:48Z | round_1 | factual-correction

Telegram is the chat prototype; and why did the email to John ask for his SQLite database?
The database request was dropped from the ask to John; real data rule D5 written into the CHARTER.

## 2026-12-13T00:31:55Z | round_1 | clarifying

Request removed from the sent email; produce the detailed plan now.

<!-- routine: 2026-12-13T02:35:32Z -->
<!-- routine: 2026-12-13T02:35:56Z -->

## 2026-12-13T02:51:09Z | round_1 | strategic

Time zones: a local Kenya time zone for the house, and a per-user one later for Telegram/WhatsApp users.
Built clock.py (PZ2_TZ, default Africa/Nairobi), all displays and SQL "today" in house time; per-user TZ deferred to the chat bursts.

<!-- routine: 2026-12-13T02:55:30Z -->
<!-- routine: 2026-12-13T02:56:43Z -->
<!-- routine: 2026-12-13T03:00:18Z -->

## 2026-12-13T03:00:35Z | round_1 | tactical

No guarantee John sets up the mailbox; plan ahead.
Intake routes A-E written into AIGILE_DESIGN.md, including a label of John's inbox and an .eml folder route.

<!-- routine: 2026-12-13T03:00:58Z -->

## 2026-12-13T10:03:42Z | round_1 | factual-correction

Before skipping a review finding, explain it properly; the explanation was inadequate.
A fresh evidence pass (all five local databases checked) and a plain explanation; the recommendation flipped from accept to fix.

## 2026-12-13T10:05:50Z | round_1 | tactical

Fix it.
Migration runner gained ADD COLUMN IF NOT EXISTS; two further minor findings fixed; review round 7 clean.

<!-- routine: 2026-12-13T10:18:58Z -->
<!-- routine: 2026-12-13T10:19:55Z -->
