# Working tools (never published)

Everything in `tools/` and `research/` is for drafting and checking. The publish
script (`.github/scripts/publish.py`) excludes both folders, so nothing here
reaches thesanjosesource.com, and changes here don't trigger the publish workflow.

| Tool | What it does |
|---|---|
| `legistar_pull.py` | Lists upcoming Council items about budgets, housing, fees, public safety, and contracts/spending. Each item gets its full Legistar website link (ID + GUID). The GitHub "Agenda pull" workflow is manual only (Actions > "Agenda pull"); its Friday schedule is off. Claude's Friday agenda pull and the Legistar capture workflow still read Legistar. |
| `check_results.py` | Shows whether Legistar has posted the result of each item from a past meeting, and whether minutes are up. |
| `cockpit/index.html` | Jay's operator cockpit: cadence, tracker evidence, next actions, path to income, weekly pipeline. Open the file in a browser; checkmarks and numbers you enter stay in that browser only. Add `?growth=0` to hide the growth lane. |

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

## generate_og_cards.py

`python3 tools/generate_og_cards.py` writes a 1200×630 JPEG social card for each
numbered brief under `assets/og/brief-N.jpg`. `python3 build.py` runs the same
step. Each card uses the brief headline and a figure already present in that
brief (`og_stat` front matter, or a dollar/percent figure in the title). Requires
Pillow. The site-wide `assets/og.jpg` is left alone for non-brief pages.

```bash
python3 tools/generate_og_cards.py
python3 tools/generate_og_cards.py --brief 4
```

## substack_copy.py (Dec 8, 2026)

`python3 tools/substack_copy.py N [--edit]` writes `out/substack/brief-N.html` (ignored by git) with the Substack title, subtitle, an X post that fits 280 characters, and the body rendered from `content/brief-N.md`. Open the file, copy the article, paste it into Substack. A new post leaves out the parts that go stale (top notes, "How to weigh in", "What happens next", "Coming up") and stops if other changeable wording such as clock times or deadlines remains; `--ack "<Jay's OK>"` keeps it as Jay's exception. Use `--edit` to keep the corrections list when updating a published post, only after Jay acknowledges that edit. This tool posts nothing. See AGENTS.md "Substack holds nothing that changes".
