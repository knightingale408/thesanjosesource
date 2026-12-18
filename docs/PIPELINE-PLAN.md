# Pipeline plan: finishing the record pipeline

Written by Claude, Mon Dec 7, 2026. Jay asked: "how do we perfect our acquisition of" Council ingestion, transcripts, budget archive, Planning Commission, votes, citations and the weekly brief. Then: "yes then plan out proceeding steps to finish implementing these steps." His yes covers this order and lets each step below be its own pull request (an exception to "one brief PR a week" in AGENTS.md, Keep it simple).

The rule across every step: **capture broadly, publish narrowly.** Storing a timestamped record costs nothing and can't be backfilled. Publishing costs Jay's hours. Nothing here adds a second voice: pages quote the record or stay silent (`docs/RECORD-SITE.md`).

## Where each stream stands (Dec 7)

| Stream | Built | Missing |
| --- | --- | --- |
| Council ingestion | `pull_legistar.py` (pages), `capture_legistar.py` (6-hourly hash-chained ledger) | PDF fingerprints off by default; no "what changed" report |
| Votes | State flips to Recorded when a minutes file appears; `data/votes.csv` has 3 hand-entered rows | Outcome and tally are typed by hand into `update_note` (see 26-1183); page body says only "State: Recorded." |
| Citations | `sources.csv` with pages, archive + SHA-256 for some sources, `validate_data.py`, `check_brief_dollars.py`, link check | No check that every figure on a page traces to a quoted source |
| Budget archive | Annual Report 2025-26 archived (sj-26-1076) | No list of the yearly budget documents; sanjoseca.gov blocks scripts, so Jay downloads |
| Planning Commission | Nothing | Not captured |
| Weekly brief | `select_brief.py`, brief pages | Fine as is; keep it a pick list |
| Transcripts | Nothing | Deferred (spec: no video summaries) |

Evidence for the vote gap: on 26-1183 (Nov 17), the Clerk's draft minutes record "Approved on the November 17, 2026 consent calendar, 9-0-2 (Absent: Foley, Cohen)", while Legistar's feed still showed no action name and no vote rows. Minutes PDFs are the vote source; the API is not.

## Step 7: Outcomes and votes from the Clerk’s minutes (built Dec 7, 2026)

**Goal:** when minutes post, each item page shows what the minutes say happened, quoted, with the tally, and the same URL updates. No recap post.

Build (one PR, Claude):
1. `scripts/minutes_extract.py`: read a minutes PDF (text layer), find each item by agenda number and file number, and keep as quotes: the action sentence, the tally (`9-0-2`), named absences/noes/abstentions/recusals, motion and second, and any resolution or ordinance number. Consent items take the consent-calendar motion and tally. Page number for each quote.
2. Item front matter gains `minutes_action`, `minutes_tally`, `minutes_absent`, `minutes_noes`, `minutes_status` (`clerk_draft` or `approved`), `minutes_page`. Written only from the extract; blank if not found.
3. `render_records.py`: the Recorded block quotes the action sentence and tally with a link to the minutes page, labeled "City Clerk draft minutes" until approved. Verbs stay on the closed list in RECORD-SITE.md.
4. `data/votes.csv`: one row per money item (the selector's money test), per-member cells derived only when the minutes name every absent/no/abstain/recused member; otherwise blank.
5. Draft → approved: when a later meeting's minutes are approved, re-extract and compare; a changed cell is a correction (correction note on the page).
6. Checks in CI: every tally sums to the 11 seats; every named member is a known councilmember slug; no Recorded item without a quote; tests on the Nov 17 and Dec 1 minutes.
7. Run it: the Wed results check (an existing scheduled task) re-pulls the last two meetings and runs the extractor. Outcome updates are corrections/data under the Dec 7 approval rule, so they publish on merge.

Jay's time: none required. Optional spot-check of 2–3 tallies against the PDF (about 5 minutes) when a meeting first comes in.
Done when: Nov 17 and Dec 1 pages show quoted outcomes from the minutes, matching the hand-typed notes, with tests passing.
Target: PR by Fri Dec 11, before the Dec 8 minutes are likely posted.

## Step 8: Citation check

**Goal:** "sourced" becomes "certified": a page fails CI if it states a dollar amount, date or count that no quoted source field or `sources.csv` row supports.

Build (one PR):
1. Extend `check_brief_dollars.py` into `scripts/check_citations.py`: for every brief, item and tracker page, every `$` figure and vote tally must appear in that page's quoted fields (memo, fiscal, minutes) or in a cited source row with a page.
2. Archive coverage report: list every `sources.csv` row with no archive copy or hash, as a CI warning (not a failure), so gaps are visible.
3. Run it in `build-check.yml`.

Jay's time: none. Done when: CI runs it on every PR and the current site passes or each exception is listed. Target: Dec 18.

## Step 9: Planning Commission and memo fingerprints, capture only

**Goal:** history starts building now; nothing new is published (so it doesn't break the spec's "no committees yet").

Build (one small PR):
1. `capture_legistar.py --body` option; add the Planning Commission body to `legistar-capture.yml` (the runner looks up the exact body name from the API first, because this sandbox can't reach Legistar).
2. Turn on `--hash-documents` for both bodies, so every memo PDF gets a SHA-256 and size in the ledger.
3. Ledger stays repo-only; no pages.

Jay's time: none. Done when: two runs show Planning Commission records and document hashes in the ledger. Target: Dec 18.

## Step 10: Budget archive list

**Goal:** every yearly budget document is archived with its hash and page cites, ahead of Budget Night (June 15, 2027).

Build (one PR):
1. `data/budget-documents.csv`: document, fiscal year, expected release (from the City's budget calendar), source_id, archived yes/no.
2. Seed it with: Proposed and Adopted Operating Budget, Proposed and Adopted Capital Budget, Annual Report, Mid-Year Budget Review, Fees and Charges, Comprehensive Annual Debt Report (file 26-1278, Dec 8), audited financial statements. Only rows for documents the City has published; future ones marked expected.
3. Process: when one is out, Jay downloads it (sanjoseca.gov blocks scripts) and drops it in chat or Drive; Claude archives it under `data/archive/`, adds the `sources.csv` row with the hash, and updates the list.

Jay's time: about 10 minutes per document, a few times a year. Target: Dec 23.

## Step 11: Record Watch report (internal first)

**Goal:** a weekly "what changed in the record" built from the ledger: new, amended or withdrawn items, late memos, replaced attachments, minutes posted.

Build (one PR):
1. `scripts/record_watch.py`: diff the ledger between two times; output a dated Markdown report under `research/record-watch/`.
2. Run it Fridays as part of the existing agenda work. Repo-only.

Publishing it is a new content segment (Jay's release approval) and was a pending Dec 6 decision; decide after two internal reports. Target: first report Dec 18 (Dec 22 and 29 meetings are cancelled, so the holiday weeks are build weeks).

## Deferred: transcripts and summaries

The spec says no video summaries. If ever wanted: store official caption text with timestamps as a source and quote it; never summarize. First check whether San José publishes caption files at all. Revisit at the May 18, 2027 review gate.

## Brief claim check (added Dec 18, 2026)

Jay asked on Dec 17, 2026 for a claim check that runs on every brief before his approval, stays silent when it passes, and tells him only when a claim isn't backed by its sources (with the corrected sentence and the source) or when the check couldn't run. It never blocks the brief. The rules are in `AGENTS.md`, "Claim check before Jay's approval". It runs in the Sat 9:51 AM task, after the second fact-check; the Sunday packet or prep runs it once if Saturday's result line is missing. Step 8 (citation check) is the build-time version for figures; this one reads whole sentences.

## Order and dates

| # | Step | PR target | Jay's time |
| --- | --- | --- | --- |
| 7 | Outcomes and votes from minutes | Dec 11 | optional 5 min per meeting |
| 8 | Citation check | Dec 18 | none |
| 9 | Planning Commission + memo hashes (capture only) | Dec 18 | none |
| 10 | Budget archive list | Dec 23 | ~10 min per document |
| 11 | Record Watch (internal) | Dec 18 first report | none until he decides to publish |
| — | Transcripts | deferred | — |

Each step is logged in the WORK LOG when it starts and when its PR merges.
