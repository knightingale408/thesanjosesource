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

## Lint

```bash
python3 scripts/lint_record_pages.py
```

That checks the generated `items/` and `meetings/` pages only.
