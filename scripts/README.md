# Pull a City Council agenda

`pull_legistar.py` reads the public Legistar API for the client `sanjose`. It does not use an API key.

It writes three things:

- `data/raw/city-council/<YYYY-MM-DD>/` — the JSON Legistar returned, unchanged
- `content/meetings/<YYYY-MM-DD>.md` — one file for that meeting
- `content/items/<file>.md` — one file per kept file number, for example `26-1183.md`

Then render the pages:

```bash
python3 build.py
```

## Date window

`--since` and `--until` are both required. Both dates are included. The body filter is an exact match on `City Council`, so a separate `City Council Closed Session` body is not included.

```bash
python3 scripts/pull_legistar.py --since 2026-11-17 --until 2026-11-17
```

A wider window is the same command with different dates:

```bash
python3 scripts/pull_legistar.py --since 2026-11-17 --until 2026-11-24
```

Commit the raw JSON, the content files, and the generated `meetings/`, `items/`, and `sitemap.xml` together.

## What it keeps

Titles that match the list at the top of `scripts/record_lib.py` (`DROP_TITLE_PATTERNS`) do not get a page. Every other file number is kept, including routine consent items. Rows with no file number are not pages.

## State

The state on each page comes from fields, not from the wording of a title:

- Meeting still ahead, or still on the meeting day: Agenda only
- Meeting date has passed, and there is no action name, no minutes file, and no vote rows: Outcome not posted
- An action name, a minutes file, or vote rows: Recorded

Matter histories count only when they include an action-name field. A later run that sees a new agenda publication time, or a changed item set, keeps the same URLs and adds `Agenda amended <date>` on the meeting page and on the item pages that changed.

Vote rows for this client come back from `/eventitems/{id}/votes`. The matter votes route is not used.

## Memo quotes

After a pull, copy the recommendation and the fiscal or cost section out of each staff memorandum. This does not rewrite them. It needs `pypdf`.

```bash
python3 -m pip install pypdf
python3 scripts/extract_memos.py
python3 build.py
```

The item file keeps both slices. The page shows the recommendation as a quote. It shows the fiscal quote only when that quote contains a number or a fee. Otherwise it says the memo does not state a resident effect.

## Update pick list

Score the item pages and write an unnumbered Update that copies each picked recommendation's first sentence. It does not rewrite them, and it does not take the next brief number.

```bash
python3 scripts/select_brief.py
python3 scripts/select_brief.py --write content/update-2026-11-17.md
python3 build.py
```

An item is in the running if the title, section, or recommendation matches ordinance, fee, rate, tax, budget, contract, housing entitlement, or utility, or if the recommendation or fiscal quote contains a dollar amount. The slate is the top eight. The first line of the Update is how many items are still outcome not posted, and the as-of time.

## Minutes re-run & vote database (`update_minutes.py`, Step 7)

Single entry point for City Clerk minutes. Checks `MeetingDetail.aspx` (or reads a local browser-downloaded PDF via `--minutes-pdf`) for Clerk minutes, matches items by agenda number + title, validates 11-seat vote tallies, updates `/meetings/<date>/` and `/items/<file>/` in place, and (with `--votes`) appends money-item roll calls (`mahan`–`foley`) to `data/votes.csv` without overwriting existing rows while writing a 5-minute spot-check sheet to `research/vote-checks/<date>.md`.

```bash
python3 scripts/update_minutes.py --meeting 2026-12-01 --minutes-pdf minutes.pdf --minutes-url "https://sanjose.legistar.com/View.ashx?M=M&ID=...&GUID=..." --apply --votes
python3 build.py && python3 scripts/lint_record_pages.py
```

## Lint

```bash
python3 scripts/lint_record_pages.py
```

That checks the generated `items/` and `meetings/` pages only.

## Lint-locked quote shortener (`shorten_recommendation.py`)

Passing `--shorten` to `select_brief.py` (or running `python3 scripts/shorten_recommendation.py --meeting <YYYY-MM-DD>`) trims San José boilerplate from each picked recommendation quote:

```bash
python3 scripts/shorten_recommendation.py --meeting 2026-12-01
python3 scripts/select_brief.py --meeting 2026-12-01 --shorten
```

Every shortened candidate — deterministic by default, or optional Gemini via `--use-model` when `GEMINI_API_KEY` is set — is checked by `verify_shortened()`:

- Any numeric token (dollar figure, percentage, year, count) not present in the item's recommendation or fiscal extract is rejected.
- Any neutrality-lint failure from `scripts/lint_record_pages.py` for the item's current `state` (disallowed outcome verbs when state is not `Recorded`, hard-banned words/phrases, unquoted `stakeholders`) is rejected.
- Whenever a candidate fails either gate, the shortener falls back to the verbatim first sentence of the recommendation quote.

## Capture with history (`capture_legistar.py`)

`pull_legistar.py` keeps only the newest JSON and makes pages. `capture_legistar.py` keeps the history: every record that is new or changed since the last run, with the time it was captured. It does not touch `content/` or any page.

```bash
python3 scripts/capture_legistar.py                          # meetings 30 days back to 30 days ahead
python3 scripts/capture_legistar.py --since 2026-11-17 --until 2026-12-08
python3 scripts/capture_legistar.py --hash-documents          # also SHA-256 each agenda, minutes and attachment PDF
python3 scripts/capture_legistar.py --changes --after 2026-12-01   # what changed, field by field
python3 scripts/capture_legistar.py --stats                   # counts, for reports
python3 scripts/capture_legistar.py --verify                  # check every ledger hash
```

- **Master copy:** `data/capture/ledger/YYYY-MM.ndjson`, committed. Append-only. One line per new version of a record (event, agenda item, matter, history row, attachment, vote, or hashed PDF) and one line per run. Each line carries the hash of the line before it, so editing any old line makes `--verify` fail.
- **Database:** `data/capture/legistar.sqlite`, not committed. Tables `runs`, `requests` (every HTTP call: time, Legistar's own `Date` header, status, SHA-256, bytes), `entities`, `versions`. If it is missing or out of step with the ledger, the script rebuilds it from the ledger first.
- **Removals:** an agenda item or attachment that drops off its list gets a "removed" version. Nothing is deleted.
- **Exit codes:** 0 ok; 2 partial (some API calls failed; what worked is kept and the failures are in `runs.error`); 3 failed (100% of API requests failed — turns `legistar-capture.yml` red).
- **What an empty field means:** the `requests` table shows exactly what Legistar returned and when. An empty votes list is evidence of what the data feed showed at that time, not of what happened at the meeting. Check the minutes before writing "not posted".
- **Schedule:** `.github/workflows/legistar-capture.yml` runs every 6 hours with `--body "City Council" --body "Planning Commission"` and `--hash-documents`, committing only the ledger to `data/legistar-capture` (never `main`, so it never starts Publish site; Planning Commission produces no public pages).

## Offline ledger link check, citation check & Record Watch

```bash
python3 scripts/check_ledger_links.py          # 1-sec offline Legistar URL + anti-API-ID + GUID consistency check
python3 scripts/check_citations.py             # brief dollar ledger + item quote check + sources.csv archive coverage
python3 scripts/record_watch.py --write        # internal weekly diff report -> research/record-watch/<date>.md
```

## Civic deadlines, vendor index & 1-page print briefs

```bash
python3 scripts/build_calendar.py --out calendar.ics                         # RFC 5545 Civic Deadlines feed
python3 scripts/build_vendors.py --json-out public-data/vendors.json         # Vendor & contract index from item quotes
python3 scripts/render_print_brief.py --brief 7 --pdf brief-7-print.pdf      # 1-page Big Vote print flyer + QR code
```

## Opt-in Q1 product generators (Civic Deadlines, Vendor Index, 1-Page Print Brief)

```bash
python3 scripts/build_calendar.py --out calendar.ics                                  # RFC 5545 meeting & comment-deadline feed
python3 scripts/build_vendors.py --json-out public-data/vendors.json                  # Contract & vendor index from memo quotes
python3 scripts/render_print_brief.py --brief 7 --pdf brief-7-print.pdf               # 1-page Big Vote print flyer + SVG QR code
```

## Civic deadlines, vendor index & 1-page print editions

```bash
python3 scripts/build_calendar.py --out calendar.ics                                  # RFC 5545 Civic Deadlines feed
python3 scripts/build_vendors.py --json-out public-data/vendors.json --csv-out data/vendors.csv
python3 scripts/render_print_brief.py --brief 7 --pdf brief-7-print.pdf               # 1-page verbatim flyer + QR code
```

## Civic deadlines, vendor index & 1-page print editions (opt-in tools)

```bash
python3 scripts/build_calendar.py --out calendar.ics                                  # RFC 5545 Civic Deadlines feed
python3 scripts/build_vendors.py --json-out public-data/vendors.json                  # Contract & Vendor Index
python3 scripts/render_print_brief.py --brief 7 --pdf brief-7-print.pdf               # 1-page Big Vote print flyer + QR
```

## Capture lines on item pages (`capture_status.py`, Jay, Dec 7, 2026)

Each item page has an "Our copy of the record" block: when we first saved the City's data-feed record, when a successful capture run last covered its meeting, and any differences from the first copy (attachments added, removed or renamed; title, agenda number or action changes). Copies that differ only in Legistar's housekeeping fields (row versions, last-modified times, sort and sequence numbers) are not listed. The block never says what changed inside a document.

```bash
git fetch origin data/legistar-capture
python3 scripts/capture_status.py --ref origin/data/legistar-capture   # writes data/capture/item-status.json
python3 build.py
```

Commit `data/capture/item-status.json` with the rebuilt item pages. Refresh it when a brief or record pull PR is made; it does not update itself yet.
