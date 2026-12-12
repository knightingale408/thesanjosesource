# Promised vs. Actual: adding a project (Jay, Dec 11, 2026)

One new project a month, at most. A project goes on the public tracker only when every field below has passed the source check (accepted-only rule, Nov 18, 2026). If one field can't be sourced, the project waits; nothing goes up half-checked.

## The five fields

| Field | What it is | Where it lives |
|---|---|---|
| Original target | The earliest completion date (and budget, if stated) in a City staff report or budget document | `data/projects.csv` `promised_completion`, `baseline_budget_usd`, `baseline_source_id` |
| Revised target | The latest target the City has stated before completion | `data/project-updates.csv` `reported_completion` |
| Construction status | Design, bid, under construction, construction complete, in the City's own words | `data/project-updates.csv` `lifecycle_stage` (quote the City's wording in `change_reason`) |
| Service status | Whether the facility is open or the service is running, and since when. "Beneficial use" or "temporary occupancy" is not the same as open | `data/project-updates.csv` `lifecycle_stage` / `change_reason` |
| Money | Original budget, current budget, and the source of any change. No totals we add up ourselves | `baseline_budget_usd`, `reported_budget_usd` |

## Checklist

1. Pick one capital project from a City status report or the Capital Budget (capital projects plus the three non-capital items from Jay's Nov 30, 2026 plan; about 12 projects in total).
2. For each field: a City document link (Legistar `LegislationDetail.aspx?ID=…&GUID=…` or `View.ashx?…GUID=…`, or a City budget PDF), a page number, and the exact quote in `data/sources.csv`.
3. Archive each source PDF with its SHA-256 (as done Dec 1 and Dec 6, 2026).
4. A second, independent check of every field against its page before `review_status` becomes accepted.
5. `python3 scripts/validate_data.py`, `python3 build.py`, the tests; one PR titled per AGENTS.md ("TRACKER: <PROJECT> — MERGE …").
6. Log the addition at the top of "Promised vs. Actual: full change history" on `/corrections/`, and replace the tracker's "Last update" line.

The first-Thursday-of-the-month Promised vs. Actual post uses the newest checked project.
