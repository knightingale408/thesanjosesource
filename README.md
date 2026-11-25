> **Purpose:** Nonpartisan weekly brief on San José City Council spending — budgets, fees, promised-vs-actual tracking.
> **Status:** Active — public at https://thesanjosesource.com
> **Stack:** Static HTML/CSS/JS, a Python page build, GitHub Actions.

---

# The San Jose Source

A free, nonpartisan weekly brief on San José City Council money decisions: budgets, fees, costs and what the City said a project would cost and when it would finish. Every factual claim links to the City's official record, mainly agendas and staff reports on [Legistar](https://sanjose.legistar.com) and City budget documents.

- **Website (master copy):** https://thesanjosesource.com
- **Substack (mirror and email list):** https://thesanjosesource.substack.com
- **X:** [@SanJoseSource](https://x.com/SanJoseSource)
- **Contact and corrections:** thesanjosesource@gmail.com
- **Byline:** J Gonzales

## What's in this repo

This repo is the master copy of the website. Pages are static HTML, CSS and JS. Brief pages are generated from `content/brief-N.md`: run `python3 build.py` and commit the generated `brief/`, homepage, `feed.xml` and `sitemap.xml` in the same change. Rules for that live in `AGENTS.md`.

| Path | What it is |
|---|---|
| `index.html` | Homepage: latest coverage, Promised vs. Actual teaser, subscribe and support links |
| `brief/1/` | Brief #1: Council housing and fee decisions Sept. 15–Oct. 6 and police recruiting overtime (with corrections log) |
| `brief/2/` | Brief #2: Measure T fire stations and police training center, planned vs. actual |
| `tracker/` | Promised vs. Actual tracker: the City's first target dates and what happened |
| `styles.css`, `app.js` | Shared styles and small scroll/nav script |
| `assets/` | Logo, icons, hero and link-preview images |
| `sitemap.xml`, `robots.txt`, `favicon.ico` | Site plumbing |
| `content/`, `build.py` | Brief source and the script that builds the brief pages, homepage list, feed and sitemap |
| `snapshot_citations.py`, `data/snapshots/` | Snapshots and SHA-256 hashes of every cited Legistar PDF, and the check that flags a City reprint (repo-only; see `tools/README.md`) |
| `.nojekyll` | Kept so a static host serves the files as they are |

The live site is https://thesanjosesource.com. This repo is not published through GitHub Pages.

## The data layer (repo-only, not published)

The tracker's evidence backbone. `data/`, `schemas/`, `scripts/` and `tests/`
stay out of the published site.

One data file **is** public, on purpose: the tracker page loads
`public-data/projects.json` (built from `data/`, accepted records only).
Anything committed to it goes live with the next publish. The older
`promised-vs-actual.csv` is kept in the repo for history but is no longer
published (Nov. 20, 2026): it showed values the tracker holds back until they
pass the source check.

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

1. Change files here. One clear commit per change.
2. Nothing goes public without Jay's explicit yes.
3. After that yes, **all** site files from this repo are published to the live host (here.now) together, never a partial list.
4. The live site is then checked to be byte-identical to the repo.

The domain stays on here.now until it can be transferred (after Dec 12, 2026); after that it can point at GitHub Pages directly.

## Editorial rules

- **Facts first, opinion labeled.** Each brief has a preview, a recap from the official record, and a clearly marked "J Gonzales's take."
- **Every factual claim links to a City document.** No guesses about motives, no rumors.
- **"Promised" means the City's own published targets,** not contractual commitments. Delays and budget differences are calculated only when City documents give exact dates or amounts; otherwise the cell says *not stated*.
- **Corrections go at the top** of the affected page, and every change to a published page is listed with the original wording.
- **Blank data fields don't prove anything.** Before saying a vote or figure was "not posted," check the meeting's minutes and attachments.

## AI assistance

Research, drafting and source checks are done with AI tools (Claude, Grok and others). A person reviews every claim against the linked source and approves every page before it goes live.
