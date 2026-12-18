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

## When Legistar refuses us

Every script in `scripts/` and `tools/` that reads Legistar opens URLs through `city_http.py`: one set of headers, one polite retry after 30 seconds on HTTP 401/403, then a stop with one `BLOCKED:` line naming the host, status and headers sent. What to do next: `docs/LEGISTAR-BLOCKED.md`. Change headers only in `city_http.py`; `tests/test_city_http.py` fails if a script sets its own.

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

## Minutes re-run (`update_minutes.py`, Step 7)

After a meeting, check whether the City Clerk has posted minutes (`View.ashx?M=M&ID=...&GUID=...`) on the meeting page and update the same `/meetings/<date>/` and `/items/<file>/` files in place. If no minutes are posted yet, it leaves every state unchanged.

```bash
python3 scripts/update_minutes.py --meeting 2026-12-01           # dry-run check
python3 scripts/update_minutes.py --meeting 2026-12-01 --apply   # write updates in place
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
- **Exit codes:** 0 ok; 2 partial (some API calls failed; what worked is kept and the failures are in `runs.error`).
- **What an empty field means:** the `requests` table shows exactly what Legistar returned and when. An empty votes list is evidence of what the data feed showed at that time, not of what happened at the meeting. Check the minutes before writing "not posted".
- **Schedule:** `.github/workflows/legistar-capture.yml` runs it every 6 hours and commits only the ledger to the branch `data/legistar-capture` (never `main`, so it never starts Publish site).

## Capture lines on item pages (`capture_status.py`, Jay, Dec 7, 2026)

Each item page has an "Our copy of the record" block: when we first saved the City's data-feed record, when a successful capture run last covered its meeting, and any differences from the first copy (attachments added, removed or renamed; title, agenda number or action changes). Copies that differ only in Legistar's housekeeping fields (row versions, last-modified times, sort and sequence numbers) are not listed. The block never says what changed inside a document.

```bash
git fetch origin data/legistar-capture
python3 scripts/capture_status.py --ref origin/data/legistar-capture   # writes data/capture/item-status.json
python3 build.py
```

Commit `data/capture/item-status.json` with the rebuilt item pages. Refresh it when a brief or record pull PR is made; it does not update itself yet.

## Outcomes from the Clerk's minutes

Legistar's data feed often has no action name and no vote rows for weeks after a meeting. The City Clerk's minutes do. After a meeting's minutes are posted (the meeting file has a `minutes_pdf`), quote each item's action and tally:

```bash
python3 -m pip install pypdf
python3 scripts/extract_minutes.py --since 2026-11-17 --until 2026-12-01 --votes
python3 build.py
```

Items are matched by agenda number, and the words after the number must match the item's title, so a wrong or shifted PDF matches nothing. Each matched item gets `minutes_action` (every "Action:" paragraph, word for word), `minutes_tally`, the named noes/absent/recused/abstained, the motion and second (the consent calendar's motion for consent items), the printed page, and `minutes_status` (`clerk_draft` until Legistar shows the minutes as Final). Per-member votes are derived only when the tally adds up to 11 and names every non-yes member. `--votes` adds money items to `data/votes.csv` and never overwrites an existing row; a difference is printed for a person to check.

The workflow `.github/workflows/record-outcomes.yml` does all of this on Wednesdays (and on demand) and pushes the result to a `data/outcomes-<date>` branch for a pull request.
