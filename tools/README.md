# Working tools (never published)

Everything in `tools/` and `research/` is for drafting and checking. The publish
script (`.github/scripts/publish.py`) excludes both folders, so nothing here
reaches thesanjosesource.com, and changes here don't trigger the publish workflow.

| Tool | What it does |
|---|---|
| `legistar_pull.py` | Lists upcoming Council items about budgets, housing, fees, public safety, and contracts/spending. Each item gets its full Legistar website link (ID + GUID). Runs automatically on Fridays (Actions > "Agenda pull"). |
| `check_results.py` | Shows whether Legistar has posted the result of each item from a past meeting, and whether minutes are up. |

```bash
python3 tools/legistar_pull.py --since 2026-10-27 --until 2026-10-27 --json
python3 tools/check_results.py --date 2026-10-20
python3 tools/check_results.py --date 2026-10-20 --file 26-1076
```

## Link checkers (two, on purpose)

`check_links.py` lives at the repo root, not in this folder. Run it on a brief before a pull request:

```bash
python3 check_links.py content/brief-2.md
python3 check_links.py --offline brief/2/index.html
```

It is the pre-publish check, and the only one that rejects a Legistar link missing its website GUID or pointing at `webapi.legistar.com`. `--offline` skips the network.

Lychee, in `.github/workflows/link-check.yml`, is the scheduled and pull-request check of every HTML page. It fetches links. It does not apply the GUID rule. Use both: Lychee for "does this URL open," `check_links.py` for "is this the Legistar website link."

## Cited-PDF snapshots and reprint checks

`snapshot_citations.py` (also `build.py --snapshot-citations` and `--check-citations`) records a SHA-256, page count and page text for every Legistar PDF cited in `content/*.md` or `data/sources.csv`. Legistar record pages (`LegislationDetail.aspx`) are not files and are skipped.

```
python3 build.py --snapshot-citations            # fetch new citations, then commit data/snapshots/ and data/sources.csv
python3 build.py --snapshot-citations --refresh  # accept a reprint: overwrite stored snapshots
python3 build.py --check-citations               # re-fetch and compare; exit 1 on a reprint
python3 build.py --check-citations --offline     # manifest and sources.csv consistency only
```

A check reports changed bytes (hash), a changed page count, cited pages whose text moved to a new page number, and a line diff for pages whose text changed. A reprint that changes a cited page needs an entry in "Corrections and updates" per `AGENTS.md`. A download the City blocks (403, timeout) is a warning and leaves the snapshot alone; `--strict` makes missing snapshots errors. Text needs `pypdf` (`pip install pypdf`) or `pdftotext`; without either, only the hash and a rough page count are kept. `.github/workflows/citation-snapshots.yml` runs the checks on pull requests and Monday mornings; run it by hand with mode `snapshot` to get new snapshots as a downloadable artifact.

## Things to know

- **Legistar's data-feed IDs are not website IDs.** Links built straight from the
  API's MatterId/MatterGuid open "Invalid parameters!". `legistar_pull.py` asks
  Legistar's gateway (`gateway.aspx?M=L&ID=<MatterId>`) for the real page and
  stores that URL. Any item marked UNRESOLVED still needs its link fixed by hand.
- **The keyword filter is a starting point, not an editor.** It catches money items
  and also some routine ones (security contract amendments, concessions). Choosing
  what's consequential is still the brief writer's job.
- **"NOT POSTED" means no entry yet,** not that nothing happened. Check the minutes
  and the meeting video before saying a vote or figure wasn't recorded.
- **`research/tracker-detail.json`** holds the richer Promised vs. Actual records
  (delay reasons, earlier revised dates, budget notes) carried over from the old
  `san-jose-source` repo. Every project is `review.status: "unverified"` until it's
  checked against its linked sources. Only verified facts move to
  `promised-vs-actual.csv` or a brief.
