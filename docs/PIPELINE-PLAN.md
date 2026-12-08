# Pipeline plan: finishing the record pipeline

Updated Dec. 8, 2026 (`maint/2026-12-post-cutover`). Reconciles the Dec. 7 pipeline plan with **Idea Scape** and `docs/RECORD-SITE.md`. All non-brief work ships in **batched maintenance PRs** (never one PR per small step).

The rule across every step: **capture broadly, publish narrowly.** Storing a timestamped record costs nothing and can't be backfilled. Publishing costs Jay's hours. Nothing here adds a second voice: pages quote the record or stay silent (`docs/RECORD-SITE.md`).

## Where each stream stands (Dec. 8, 2026)

| Stream | Status | Notes |
| --- | --- | --- |
| Council ingestion | **Built & upgraded** | `pull_legistar.py`, `capture_legistar.py` (`--hash-documents` on by default, fails red on 100% outage), `check_ledger_links.py` (1-sec offline CI cross-check) |
| Votes (Step 7) | **Consolidated** | Unified into `scripts/update_minutes.py` (title-checked matching, 11-seat tally validation, `data/votes.csv` non-overwrite writer, `research/vote-checks/<date>.md` 5-min spot-check sheet); supports local `--minutes-pdf` while Legistar returns Akamai 403 |
| Citations (Step 8) | **Built (report mode)** | `scripts/check_citations.py` + archive coverage report wired into `build-check.yml` in warning-first mode before `--strict` |
| Planning Commission (Step 9) | **Capture-only wired** | Added `--body "Planning Commission"` to `legistar-capture.yml` with `--hash-documents`; zero public pages |
| Budget archive (Step 10) | **Checklist seeded** | `data/budget-documents.csv` tracks annual budget cycle ahead of Budget Night (June 15, 2027), starting with Debt Report `26-1278` |
| Record Watch (Step 11) | **Built (internal)** | `scripts/record_watch.py` generates dated ledger-diff reports under `research/record-watch/`; repo-only until two clean cycles |
| Weekly brief | **Built** | `select_brief.py` + lint-locked `shorten_recommendation.py`; keep as a pick list |
| Transcripts | **Deferred** | Spec bans video summaries; revisit May 18, 2027 (quote official timestamped captions only if ever added) |

## Batch 1 — Post–Dec. 12 Maintenance Batch (`maint/2026-12-post-cutover`, ONE PR)

Built together in one branch:
1. **Step 7 Vote Database Consolidation (`scripts/update_minutes.py`):** Absorbs title-checked matching, 11-seat tally validation, and per-member roll calls (`mahan`–`foley`) into `data/votes.csv` (never overwriting existing rows), generates `research/vote-checks/<date>.md` spot-check sheets, and deletes redundant `extract_minutes.py`, `minutes_extract.py`, and `.github/workflows/record-outcomes.yml`.
2. **Step 8 Citation Check (`scripts/check_citations.py`):** Runs `check_brief_dollars.check()`, checks item `update_note` dollars/tallies against quoted fields, and prints `data/sources.csv` archive/hash coverage. Runs in warning/report mode in `build-check.yml` for one cycle before switching to `--strict`.
3. **Step 9 Capture Upgrades (`scripts/capture_legistar.py`, `.github/workflows/legistar-capture.yml`):** Turns `--hash-documents` on by default, captures Planning Commission (ledger-only, no pages), and exits code 3 (`status="failed"`) when 100% of API requests fail so total Legistar outages turn CI red.
4. **Offline Legistar Ledger Link Check (`scripts/check_ledger_links.py`):** 1-second offline CI verification of Legistar URL format, anti-API-ID guard, cross-page GUID consistency, and capture-ledger coverage.
5. **Step 10 Budget Archive List (`data/budget-documents.csv`):** Fixed annual list of San José budget PDFs through June 15, 2027 Budget Night (Jay downloads manually in browser; agents archive + SHA-256 hash).
6. **Step 11 Internal Record Watch (`scripts/record_watch.py`):** Diffs the capture ledger and writes dated internal Markdown reports to `research/record-watch/<date>.md`.

## Batch 2 — Q1 2027 Extensions (Queued From *Idea Scape*, ONE PR)

Every item below builds automatically from data already collected in the repo, adding zero weekly research hours:
1. **Civic Deadline Feed (`/calendar.ics`):** Auto-generated iCalendar feed from `content/meetings/*.md` (meeting dates + Mon. 5 p.m. comment deadlines).
2. **Contract & Vendor Index (`/vendors/`) + Council Member Voting Cards (`/council/`):** Auto-generated from `/items/<file>/` quoted recommendations/fiscal slices and `data/votes.csv` (once 3+ meetings have verified votes).
3. **Big Vote 1-Page Print Generator (`scripts/render_print_brief.py`):** 1-command US Letter print sheet using verbatim brief copy + QR code back to `/brief/N/` for 3–5 major votes per year.
4. **Cloudflare R2 Public-Record PDF Mirror:** Post-cutover R2 mirror of cited City PDFs with `"Archived copy (captured YYYY-MM-DD, SHA-256 verified)"` badges on `/items/<file>/`.

## Deferred (Revisit May 18, 2027)

- Committee public pages (capture-only until Council runs smoothly for a quarter).
- Meeting transcripts/summaries (quote timestamped official captions only, never summarize).
- Automated email/SMS outcome alerts (RSS-first via `feed.xml` until `data/votes.csv` runs cleanly for a quarter).
