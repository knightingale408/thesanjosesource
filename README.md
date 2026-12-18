> **Purpose:** Nonpartisan weekly brief on San José City Council spending — budgets, fees, promised-vs-actual tracking.
> **Status:** Active — public at https://thesanjosesource.com
> **Stack:** Static HTML/CSS/JS and a Python page build.

---

# The San Jose Source

A free, nonpartisan weekly brief on San José City Council money decisions: budgets, fees, costs and what the City said a project would cost and when it would finish. Every factual claim links to the City's official record, mainly agendas and staff reports on [Legistar](https://sanjose.legistar.com) and City budget documents.

- **Website (master copy):** https://thesanjosesource.com
- **Substack (mirror and email list):** https://thesanjosesource.substack.com
- **X:** [@SanJoseSource](https://x.com/SanJoseSource)
- **Facebook:** [The San Jose Source](https://www.facebook.com/TheSanJoseSource/)
- **Contact and corrections:** thesanjosesource@gmail.com
- **Byline:** J Gonzales

## What's in this repo

This repo is the master copy of the website. Pages are static HTML, CSS and JS. Brief pages are generated from `content/brief-N.md`: run `python3 build.py` and commit the generated `brief/`, homepage, `feed.xml` and `sitemap.xml` in the same change.

| Path | What it is |
|---|---|
| `index.html` | Homepage: latest coverage, Promised vs. Actual teaser, subscribe and support links |
| `brief/N/` | Brief pages, one per brief, generated from `content/brief-N.md` |
| `update/` | Off-schedule Updates |
| `items/`, `meetings/` | Record pages for Council agenda items and meetings |
| `corrections/`, `about/`, `budget-basics/` | Corrections log, About page, budget explainer |
| `tracker/` | Promised vs. Actual tracker: the City's first target dates and what happened |
| `styles.css`, `app.js` | Shared styles and small scroll/nav script |
| `assets/` | Logo, icons, hero and link-preview images |
| `sitemap.xml`, `robots.txt`, `favicon.ico` | Site plumbing |
| `content/`, `build.py` | Brief source and the script that builds the brief pages, homepage list, feed and sitemap |
| `.nojekyll` | Kept so a static host serves the files as they are |

The live site is https://thesanjosesource.com.

## The data layer (repo-only, not published)

The tracker's evidence backbone. `data/`, `schemas/`, `scripts/` and `tests/`
stay out of the published site.

One data file **is** public, on purpose: the tracker page loads
`public-data/projects.json` (built from `data/`, accepted records only).
Anything committed to it goes live with the next publish. The older
`promised-vs-actual.csv` stopped publishing Nov. 20, 2026 (it showed values the
tracker holds back until they pass the source check) and was removed from the
repo Dec. 6, 2026; its history stays in git.

| Path | What it is |
|---|---|
| `data/projects.csv` | Canonical project records: identity + baseline commitment |
| `data/project-updates.csv` | Append-only updates: each reported position, with review status |
| `data/sources.csv` | Provenance records: document, meeting, pages, retrieval, hash |
| `data/categories.json` | Category keys and labels |
| `schemas/` | JSON Schemas for projects, updates, sources and brief front matter |
| `scripts/validate_data.py` | Structural + editorial + plausibility checks; fails CI on errors |
| `scripts/calculate_deltas.py` | Deterministic budget/schedule deltas |
| `scripts/build_public_data.py` | Validates, then generates `public-data/projects.json` |
| `tests/` | Unit tests with small fixtures |
| `METHODOLOGY.md`, `DATA_DICTIONARY.md`, `CORRECTIONS.md`, `CONTRIBUTING.md` | Policy and field definitions |

Working rules: updates are append-only, missing values are "not reported"
(never zero), only accepted records reach production, and a PR that changes
`data/` must include the regenerated `public-data/projects.json`.

## How the site gets updated

Changes are reviewed before they go live. New briefs and pages are approved by the editor before publication; corrections are made openly, as described under Editorial rules below.

## Editorial rules

- **Facts first, opinion labeled.** Each brief has a preview, a recap from the official record, and a clearly marked "J Gonzales's take."
- **Every factual claim links to a City document.** No guesses about motives, no rumors.
- **"Promised" means the City's own published targets,** not contractual commitments. Delays and budget differences are calculated only when City documents give exact dates or amounts; otherwise the cell says *not stated*.
- **Corrections go at the top** of the affected page, and every change to a published page is listed with the original wording.
- **Blank data fields don't prove anything.** Before saying a vote or figure was "not posted," check the meeting's minutes and attachments.
