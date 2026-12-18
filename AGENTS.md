# AGENTS.md: rules for AI coding tools in this repo

Read this before changing anything. It applies to Cursor, GitHub Copilot, Claude Code and any other agent working in `knightingale408/thesanjosesource`.

## Pre-flight check: every agent, every time (Jay, Nov 24, 2026)

Applies to Claude, Cursor, GitHub Copilot, Perplexity, Grok and Gemini. Run it before you change anything and again before you open a PR:

```
python3 tools/preflight.py
```

If you can't run commands, check the same three things by hand:

1. **Right repo.** The repo is `knightingale408/thesanjosesource`. Never `knightingale408/fiscal-os` (the old repo; Jay calls it "OLDSSJFISCLOSREPO") and never `san-jose-sourcearchive`. In Cursor Cloud Agents, pick the `knightingale408/thesanjosesource` environment by name; the old environment called "THESANJOSESOURCE" points to fiscal-os.
2. **PRs only.** Work on a branch and open a pull request. Only Claude merges, under "Merging" below; no other agent merges. No agent approves a deployment or publishes anything Jay has not approved.
3. **No work on a brief that's queued to publish.** Don't change a `content/brief-N.md` that another open PR changes, or that a waiting Publish site run is about to publish. Tell Jay instead.

If any check fails, stop, log it in the WORK LOG ("STOPPED: pre-flight"), and tell Jay. The **Agent pre-flight** workflow runs the same check on every PR.

## The record site (Jay, Nov 25, 2026)

The record site is the product. The weekly brief is a pick list from the item pages, using the same sentences, with no second voice. One URL per City Council meeting (`/meetings/<YYYY-MM-DD>/`) and one URL per file number (`/items/<file>/`, for example `/items/26-1183/`). Source files are `content/meetings/` and `content/items/`. Raw Legistar JSON stays in `data/raw/`. `python3 build.py` renders the pages and adds them to `sitemap.xml`.

State words come from fields only: Agenda only, Outcome not posted, or Recorded. Do not infer an outcome from the wording of a title or a memo. The pull has to be able to leave a page as Outcome not posted.

A neutrality lint runs on the generated `items/` and `meetings/` pages (`python3 scripts/lint_record_pages.py`). Approved, denied, continued, referred, adopted, and amended are allowed only when the page state is Recorded. The hard bans are in that script.

Step 5 stores the recommendation and the fiscal or cost section on the item file as quotes. `python3 scripts/extract_memos.py` does that. The page shows the quotes and does not paraphrase them. Step 6 is the pick list: `python3 scripts/select_brief.py` scores item pages and copies each picked recommendation's first sentence, with a link to that page. It adds one line for how many items are still outcome not posted, and the as-of time. An off-schedule pick list is an unnumbered Update (`content/update-<YYYY-MM-DD>.md`, published at `/update/<YYYY-MM-DD>/`). It does not take the next brief number. Do not write a second version of those sentences, and do not write a separate version for X. Step 7, the minutes re-run, is still later. Do not add a model or a rewriter until Jay asks. Do not add file-number links into existing briefs.

Full spec, in Jay's words: `docs/RECORD-SITE.md`. How to run a pull: `scripts/README.md`.

## What this repo is

The master copy of **thesanjosesource.com**, a free, nonpartisan weekly brief on San José City Council money decisions. Substack and X mirror the website. The owner and only approver is **Jay** (byline **J Gonzales**; use no other name for him anywhere).

## Merging (Jay, Dec 6, 2026; widened Dec 18, 2026)

Jay assigned merging to Claude on Dec 6, 2026: "i want to assign you merging runs from now on." On Dec 18, 2026 he dropped his PR review: "I'm tired of reviewing the pull requests. They're good. Just push them through." He keeps the Publish site approval for new content (see "The approval gate"). This is standing; it does not expire.

1. **Claude merges every PR** in this repo once its checks pass, without waiting for Jay's review. That includes workflow, tooling, rules and content PRs, PRs from other agents, and PRs that earlier said "Jay decides". The checks: the required checks pass (Check build, Agent pre-flight, validate); `tools/preflight.py` passes; no "[JAY TO WRITE" placeholder or "Needs check" verification flag remains. Claude marks its own draft PRs ready when they are done. Use a normal merge, never `--admin`.
1a. **Cross-check before merge (Jay, Dec 18, 2026).** A fresh reviewer that did not write the change (a new subagent or session) critiques the diff: source claims, figures and links. Claude fixes what it finds, then merges. This is not a stop: nothing here sends a PR back to Jay. Copilot's PR review is optional.
2. **Never merged by an agent:** a PR that touches the domain, DNS, registrar, hosting (here.now or Cloudflare settings), payments or secrets, and the parked drafts #169 (Cloudflare cutover) and #146 (private-repo prep). Claude tells Jay when those are ready instead.
3. **Merge order:** when two PRs both wait to publish, merge them back to back so one Publish run carries both. Tell Jay which run is the newest; older waiting runs are his to cancel.
4. **Jay's one step: approving the Publish site `release-approval` step when a merge releases new content.** It stays his yes for the website, Substack, X and the Facebook Page. Other merges publish without it. Agents never approve or cancel deployments.
5. Other agents (Perplexity, Grok bots) never merge, publish or post. On Dec 10, 2026 Jay made Claude's merging permanent: "Keep merging yes Claude is my second in command for the sjs project."
6. If Jay does something himself, he tells Claude, and Claude logs it in the WORK LOG.
7. Every merge gets a WORK LOG line: PR, checks passed, time.

### Fewer asks (Jay, Dec 11, 2026; standing)

Jay said "yes" on Dec 11, 2026 (about 7:42 PM PT) to three standing rules, so small decisions stop reaching him one card at a time:

1. **Data-only PRs merge without asking.** A PR that changes no file on the public site (for example `data/`, `docs/`, `research/`, `scripts/`, `tests/`) merges once its checks pass, under rule 1 above.
2. **Corrections that the official record proves go ahead without a card.** If an official City record (minutes, memo, agenda, Legistar record) shows a published sentence is wrong, Claude corrects it: a dated note at the top of the page, the original wording under Corrections and updates, an entry on /corrections/, and the mirror fixes under "Changing a published page". Jay sees these in the weekly summary. A correction that needs judgment, or a source that conflicts with another source, still goes to Jay.
3. **Sequencing is Claude's call.** Which PR merges first, merging main into a branch, and timing go ahead without asking Jay.

Everything else waits for the Sunday packet. Jay's live tasks are approving Publish site on Monday and anything about money or accounts. The "Never merged by an agent" list above still applies, and checks still have to pass: these rules do not let anyone override a failed pre-flight.

## The approval gate (never work around it)

1. No new content goes public without Jay's yes. Jay, Dec 7, 2026: "turn off approval rule, only leave it for release of a new online content segment not corrections or formatting adjustments." **Approving the Publish site `release-approval` step is that yes** (was the `production` deployment, Jay, Nov 19, 2026): one approval covers the website, Substack, X and the Facebook Page (added Dec 5, 2026) for that publish. No separate chat yes is required besides that click. Wherever this file still says Jay approves the `production` deployment, read it as this step.
   - **New content** (waits for Jay): a new brief, a new Update, a new page, or a draft page going public (its `draft: true` line or noindex tag removed). `.github/scripts/classify_release.py` decides by comparing the push with the last successful publish; if it finds no earlier publish, it waits for Jay.
   - **Publishes on merge** (no approval step): corrections to published pages, formatting and styling, tracker data, record pages (`items/`, `meetings/`) from Legistar pulls, and tooling. Corrections still need their correction notes and mirror fixes under "Changing a published page".
2. Every change goes on a branch and into a pull request. Never push straight to `main`.
3. Merging to `main` starts the **Publish site** workflow. Its `classify` job checks for new content; new content waits for Jay to approve `release-approval`. Then it publishes all site files to here.now through the `production` environment (secrets only, no required reviewer since Dec 7, 2026) and checks live = repo byte for byte.
4. Don't approve deployments, bypass branch rules, or merge with `--admin` unless Jay asks for that exact PR in the current session.
5. Don't touch the domain, DNS, registrar, here.now settings, Stripe, Substack payments or repo secrets.

## How the site is built

- Source for each brief: `content/brief-N.md` (front matter plus body). Read `content/README.md` before adding one.
- `python3 build.py` builds `brief/N/index.html`, refreshes the homepage list, `feed.xml` and `sitemap.xml`. **Run it after any change to `content/` or `build.py`, and commit the generated files in the same PR**, so the repo matches what goes live.
- The same command renders `meetings/` and `items/` from `content/meetings/` and `content/items/`, and adds those URLs to `sitemap.xml`. Commit the generated record pages in the same PR. The pull is `python3 scripts/pull_legistar.py` (see `scripts/README.md`).
- Optional build setting: `CF_ANALYTICS_TOKEN`. When set, the shared page head includes the Cloudflare Web Analytics beacon; when empty or unset, the build outputs no beacon. The token is not in the repo yet.
- Static HTML/CSS/JS. No frameworks, no npm, no build tools beyond `build.py`. No cookies and no third-party trackers except that Cloudflare beacon when the token is set.
- `.github/scripts/publish.py` defines the deployment file list through `EXCLUDE_EXACT` and `EXCLUDE_PREFIX`, excluding repository-only files and directories. All other tracked files are uploaded to the public site; keep private notes, keys and drafts out of those paths.
- `python3 build.py` rewrites `feed.xml` only when a brief item changed. The committed `lastBuildDate` stays put on a rebuild of the same briefs, so a clean `git diff` after `build.py` means the generated pages match the commit.
- `.github/workflows/build-check.yml` runs that check on every pull request. A `content/` change that does not commit the regenerated `brief/`, `index.html`, `feed.xml` and `sitemap.xml` fails CI.

## Operational conduct stays private (Jay, Dec 10, 2026)

Jay: "I want all operational conduct considered secret info." Which AI tools, bots, agents, hosts, workflows and internal processes run The San Jose Source is kept off every reader-facing surface: the site, Substack, X, Facebook, print and emails. Public pages describe the reporting method (sources, fact-checking, labels, corrections), not the tooling. This replaces the Handbook rule that About pages state AI use openly.

Two exceptions wait for Jay: the privacy note that names the web host's page-view counts, and past entries on /corrections/, which keep their original wording.

## Naming and labels (adopted Nov 18, 2026)

- Label above the headline: timing only, specific to that piece, e.g. `Before the Nov. 17 vote`, `Decided Sept. 15–Oct. 6`, `Promised vs. Actual`. The headline names the topics; the publish date goes in the byline (`meta_line`). Never a generic label like "Council Preview." Full rules in `content/README.md`.
- No brief numbers in anything readers see (Jay, Dec 10, 2026: "Brief # out of public"). Labels, buttons, link text and Substack subjects use the timing label or the topic. This replaces the Nov 30, 2026 "Brief #N" rule. The number stays internal: file name, `/brief/N/` address and working notes.
- Numbers follow publish order, set the file and address (`content/brief-4.md` → `/brief/4/`), and are never reassigned. Never change an existing `/brief/N/` address.
- Off-schedule posts are unnumbered "Updates". Updated Nov 30, 2026. The earlier example was `Update · Nov. 20`.

## Facts and sources

- Every factual claim links to an official City record, usually San José Legistar or a City budget document.
- Legistar links must use the **website** ID and GUID from the agenda page (`LegislationDetail.aspx?ID=…&GUID=…`). Never build links from the API MatterId; they open "Invalid parameters!".
- Cite page numbers for PDFs. Keep City wording such as "approximately". Don't compute new totals, delays or percentages unless the source gives the inputs exactly.
- An empty field in Legistar's data feed doesn't mean nothing happened. Check the minutes before writing "not posted".
- Don't change a fact, figure, quote or source unless Jay asked for that exact change.

## Changing a published page

- Every change to a published page gets an entry in that page's "Corrections and updates" list **and** on `corrections/index.html`, quoting the original wording and dating the change.
- Corrections go at the top of the affected page. Nothing is removed without a record.
- A correction is not done until the mirrors match: correct or reply to any X post that repeats the old wording, then log it in the WORK LOG. Substack posts are not edited any more (see "Substack holds nothing that changes" below) unless Jay acknowledges that one edit first.

### Time passing vs. factual errors (decided Dec. 16, 2026)

- **Routine date/deadline passage is automated, not a manual PR.** New briefs set `meeting_date` (and optional `meeting_url`) in front matter so the page automatically switches its top status banner from `Upcoming` to `Meeting day` to `Meeting held` in Pacific Time. Do **not** open PRs or edit Substack/X posts solely to state that a comment deadline or meeting date has passed.
- **Evergreen eComment wording:** Do not hardcode volatile minute-level eComment cutoffs (e.g., `1:10 p.m.` vs. `12:56 p.m.`) in briefs or social posts. Link directly to the City's eComment page for the current cutoff time, and cite the agenda's 5 p.m. Monday email rule.
- **Immutable dispatches:** `thesanjosesource.com` is the living record. Substack emails and social posts are dated dispatches. Reply on X only for a **factual error/correction** or a posted **official Council outcome/vote**, not routine calendar passage. Substack: see the next section.

### Substack holds nothing that changes (Jay, Dec 17, 2026; a speed bump, not a ban)

Jay: "anything that we can't automate, we want to try to avoid presenting" and "let's not present any information that needs altering or updating in the future." Published Substack posts can't be edited automatically, so:

- **The Briefs 4 and 6 Substack fix (Dec 16, 2026) is the last Substack edit.** After it, published Substack posts stay as sent. Outcomes, passed deadlines and corrections go on the site page and `/corrections/` only.
- **New Substack posts carry only what stays true after the send:** the headline, deck, the story, figures with their sources, and the take. Leave out top `Update`/`Correction` notes, "How to weigh in", "What happens next", "Coming up", clock times, comment deadlines, eComment cutoffs and "not posted yet" status lines. One closing line sends readers to the web page, which keeps deadlines, meeting times, the vote and corrections current.
- `python3 tools/substack_copy.py N` does this: it drops those parts and **stops** if other wording that may need updating is left in the body (clock times, "deadline", "eComment", "comments due", "has passed", "not posted", and similar).
- **Exceptions need Jay's acknowledgment, each time.** If something changeable has to go on Substack (or a published Substack post has to be edited), ask Jay first, then run the script with `--ack "<Jay's words and date>"`; the copy page shows it, and the WORK LOG line quotes it. A rule change later is Jay's to make; until then, ask.
- Substack Notes follow the same rule: no deadline or "comments due" Notes.

### Mirror edits (Jay, Dec 8, 2026)

- **Check the live post first.** Before you act on a mirror file, a WORK LOG line or STATUS, open the live Substack post and the X thread. Those notes go out of date. On Dec 6 a mirror file listed the X reply as not yet posted when two replies already existed, and it didn't know about saved Substack drafts. When fetching with a tool, add a cache-busting query (`?v=<date>`), because cached copies showed October versions.
- **A Substack edit is done only when Update is clicked and the live post shows it.** A saved draft is not live. On Dec 3 five edits were saved and never published, so Brief #4 showed "$50,000" until the morning of the Dec. 8 vote. Reload the public URL, confirm the title and the first note, and only then log "done".
- **Make the copy with `python3 tools/substack_copy.py N`** (add `--edit` for a published post, only after Jay acknowledges that edit). It renders from `content/brief-N.md` with the site's own renderer, then you paste the rendered page, not the Markdown. Retyping Markdown dropped the comma after bold labels and turned "&" into "&amp;". Don't copy from the live site page either: its correction chips drop the comma by design.
- **Never open X's Boost or Promote screen.** It opens with a saved card and a $1,000 default, one tap from spending money (RED tier).

## Link checks

Two checkers, used for different jobs:

- `python3 check_links.py <file>` is the pre-publish check for one brief or page. It is the checker that rejects a public Legistar link built from the Web API. `LegislationDetail.aspx` must include both `ID` and `GUID`, `View.ashx` must include `GUID`, and `webapi.legistar.com` is not a citation. Those are errors, not warnings. `--offline` checks that format only and does not fetch URLs. HTML `&amp;` in query strings is unescaped before the check.
- Lychee (`.github/workflows/link-check.yml`) is the sitewide HTTP check. It runs on every pull request, on Monday mornings, and again against the live sitemap after a publish. It follows the links on the pages. HTTP 403 and 429 count as reachable, because some City hosts block automated clients, and concurrency is capped so Legistar does not answer with false 404s. Lychee does not know the GUID rule; `check_links.py` does. On a pull request it skips the site's own `/brief/`, `/items/`, `/meetings/`, and `/update/` URLs, because those pages 404 until they are published. The Monday run still checks them.

A change that only edits `link-check.yml`, `build-check.yml`, `agenda-pull.yml` or `check_links.py` does not start **Publish site**. A change to `publish.yml` does, on purpose.

### Publishing checks vs. auditing checks (Jay, Dec 7, 2026)

City servers never decide whether a brief goes out.

- **Publishing checks** (Publish site, Check build, Agent pre-flight, validate) use only things this repo controls: `build.py` runs clean, `check_links.py --offline`, the neutrality lint, the tests, `scripts/validate_data.py`, live = repo byte for byte, and our own pages returning 200. A City host being down, slow or refusing bots must never turn these red. Legistar hosts (`sanjose.legistar.com`, `legistar.granicus.com`) are excluded from Lychee in these runs (PR #122).
- **Auditing checks** (Lychee against City sites, Legistar capture diffs, archive and SHA-256 checks) run on their own schedule and report problems in a log, issue or PR comment. They never block the Monday publish. A dead City link found by an audit is flagged and fixed in a normal PR; the citation stays.
- **When Legistar blocks our scripts** (HTTP 401/403, "Access Denied"): scripts go through `scripts/city_http.py`, which retries once after 30 seconds with the same headers and then stops the run with one `BLOCKED:` line (host, status, headers sent). Never rotate User-Agents, use proxies or otherwise get around a City block. Follow `docs/LEGISTAR-BLOCKED.md`: check the official Web API, use Jay's browser for manual downloads, and ask the City Clerk for access.
- **Approved for after Dec 12, 2026 (not built yet):** an offline check that compares every Legistar `LegislationDetail.aspx` and `View.ashx` ID/GUID on the site against the capture ledger (`data/capture/`), so link format and identity are verified without fetching City pages.
- **Dec 12 cutover checklist item:** before the first publish to Cloudflare, turn OFF Scrape Shield → Email Address Obfuscation in the Cloudflare dashboard. Otherwise Cloudflare rewrites the email address in the served HTML and the live = repo check fails.

## Before you open a PR

**PR titles for content publishing (Jay, Dec 10, 2026; standing).** Every PR that publishes or changes reader-facing content (briefs, Updates, item and meeting pages, corrections, About, tracker, homepage) gets a title in ALL CAPS that names what it is and the intended merge and publish date and time in Pacific time. Example: `BRIEF: DATA CENTER FEES — AUTO-MERGE SUN DEC 13 7 PM PT, PUBLISH MON DEC 14 9:30 AM PT`. Only PRs on the "Never merged by an agent" list wait on Jay; say so in the title: `... — JAY DECIDES, TARGET MERGE SUN DEC 13 7 PM PT`. When the plan moves, rename the PR in the same step. Workflow, data-only and docs PRs keep plain titles. **Scheduled steps say AUTO (Jay, Dec 18, 2026):** when a PR title, post or status line names a step that runs on a schedule (merge, post), put "AUTO" before it so Jay knows it isn't manual, e.g. `AUTO-MERGE SUN DEC 20 6:37 PM PT`. A step that needs Jay (the Publish site approval) never says AUTO.

1. `python3 build.py`
2. `python3 check_links.py content/brief-N.md` for any brief you touched (or `brief/N/index.html` after building)
3. One clear commit per change, written in plain English
4. The PR description lists: what changed, Jay's approval (date), and what was checked. Say "No facts changed" only if that's true.
5. A failing **Check links** run must be explained in the PR. A known dead City link is a reason to flag it, never a reason to delete a citation.

## Coordination

- Claim the task in the Drive Doc **WORK LOG - who is doing what** before starting; mark it DONE or STOPPED with the PR link after.
- The GitHub Project board "The San Jose Source" is the single status page. Notion is retired.
- One task list, one rule set (Jay, Dec 8, 2026): the GitHub Project board is the only task list; Linear, monday.com and Daily Tasks are not used for TSJS tasks. Rules live in this file; current state lives in `claude/STATUS.md` in the project files (it is not in this repo).
- Ownership and licensing (Jay, Dec 8, 2026): all TSJS accounts are owned by knightingale408@gmail.com, with thesanjosesource@gmail.com as backup admin. Brief text is CC BY 4.0; site code and the data pipeline are all rights reserved (see `LICENSE.md`). No money from City vendors, registered lobbyists or PACs.

## Weekly operating model (adopted Nov 20, 2026; updated Nov 24, 2026)

- **Workers:** Claude and Perplexity only. **Grok, Cursor and Copilot are retired for this repo as of Nov 26, 2026** (Jay moved the date up from Dec 13). They don't open PRs, push branches or comment here, except that Copilot's PR review may run as the optional second reviewer in "Merging" 1a. Claude may merge their open PRs once checks pass (see "Merging").
- **Claude** runs the week (times below are the Nov 24 plan; the "Weekly schedule" section above replaces them once Jay retimes the tasks): Fri agenda pull, Sat draft + fact-check + PR, Sun 3:34 PM packet (asks Jay for his take on the PR), Sun 6:37 PM prep (inserts Jay's take or removes the placeholder, rebuilds, pushes, then merges under "Merging"), Mon 5:34 AM pre-flight, Mon 7:04 AM Substack + X posting of a brief Jay already approved, Wed results check. Claude works on branches and opens PRs itself.
- **Perplexity** is the independent reviewer (Saturdays since Dec 5, 2026; was Tuesdays) and researches on request. It may open PRs (Jay, Nov 24, 2026); it never merges or publishes. Claude merges its PRs once checks pass (Jay, Dec 18, 2026).
- **Grok (Alfred, Webby):** retired Nov 26, 2026. Its weekly leads routine is paused; Claude's Friday agenda pull covers research leads.

## Weekly schedule (Jay, Dec 5, 2026; optimized; trial for four Council-meeting weeks)

Jay asked on Dec 5, 2026 for the whole week to be planned for reader reach and quality, with no Sunday-hour limit. Pacific time. "Meeting" = the Tuesday Council meeting **this** week; "next meeting" = the one 8 days after Monday, which this Monday's brief previews (G7; the 7-day rule is unchanged). Evidence used: the Dec. 15 agenda was first published Thu Dec 3 about 4:26 PM; the Dec. 1 actions were still not posted on Dec 2.

| When | Who | What |
|---|---|---|
| Thu 8:04 PM | Claude task | Agenda pull for next meeting (moved from Fri 7:52 AM). No Friday fallback since Dec 7: if the agenda wasn't posted Thursday, the Friday draft does the pull itself |
| Fri 12:51 PM | Claude | Draft brief + fact-check file + draft PR (moved from Sat 8:51 AM) |
| Sat 9:51 AM | Claude task | Second, independent fact-check of every claim against its source; fixes pushed to the PR. Then the silent claim check (see "Claim check before Jay's approval") |
| Sun 10:04 AM | Claude task | Packet to Jay (moved from 3:34 PM): PR link, open items, take angles, and the week's post pack |
| Sun by 6:00 PM | Jay (optional) | His take as a PR comment |
| Sun 6:37 PM | Claude task | Prep: insert or remove the take, re-check the agenda for amendments, rebuild, checks; merge (see "Merging") |
| Sun 6:45 PM – Mon 9:15 AM | Jay | Schedule the week's posts in Substack, X and Meta Business Suite |
| **Mon 9:30 AM** | **Jay** | **Approve the Publish site run: brief goes live** (Jay's choice, Dec 5) |
| Mon 9:45 AM | Claude task | Live check: page returns 200 and matches the repo. If not live, tells Jay to move the 10:00 email |
| Mon 10:00 AM | Substack (scheduled by Jay) | Brief email |
| Mon 11:30 AM | X + Facebook (scheduled) | Deadline weeks: "Comments due 5 p.m. today" for this week's meeting, linking the brief that previewed it |
| Mon 12:30 PM | Facebook (scheduled) | Brief lead |
| Mon 2:15 PM | X + Substack Note (scheduled) | Brief lead |
| Tue 12:15 PM | X + Facebook (scheduled) | Meeting day: time, place, and the items the brief covered |
| Wed 1:04 PM | Claude task | Results check (moved from 8:51 AM): reads the City's action record and fills the Wed post text, or "not posted as of …" |
| Wed 3:00 PM | Jay (by hand) | Results post on X + Facebook, copied from the record; skip it if nothing is posted |
| Wed 4:47 PM | Claude task | Review: Substack mirror check, corrections PR if needed (merged under "Merging"), weekly scorecard in the WORK LOG, one proposed change |
| Thu 9:04 AM | Claude task | Results re-check if Wednesday found nothing |
| Thu 12:30 PM | X + Facebook (scheduled); Substack Note only for content that stays true (no deadline Notes, Jay Dec 17) | Default: "comments due Mon 5 p.m." for next meeting (G2). If the results were posted only on Thursday, those go here instead. First Thursday of the month: Promised vs. Actual item |
| Fri–Sun | none | No public posts |

Rules every slot keeps:
- Posts copy published sentences (record-site rules above: no second version for X). A short timing label ("Today:", "Comments due 5 p.m. today") is the only added text.
- Results posts wait for the City's action record. Never state an outcome before it exists.
- Agents never post, schedule or approve in Jay's accounts; Jay does those by hand.
- Weeks without a meeting (Dec 21 – Jan 3; other cancelled weeks): no deadline, meeting-day or results posts, and they don't count toward the four trial weeks. Off-Mondays get the unnumbered Update in the 9:30 slot.
- After four meeting weeks, compare each slot and keep the best one.

### Claim check before Jay's approval (Jay, Dec 17, 2026; standing)

Jay: "I want it to run. I want to be known when it fails. And if it works, I want to forget about it because I don't even know it's there."

1. **When:** on every brief and Update, after the draft and fact-check and before the brief reaches Jay (the Sunday packet and his Publish site approval). The Sat 9:51 AM task runs it. If its result line is missing when the Sunday packet or prep runs, that run does the check once itself.
2. **What:** every factual sentence in `content/brief-N.md` (or `content/update-<date>.md`) is compared with the City records it cites: the agenda item, staff memo or report, and minutes. First collect the source text (the item page's quoted memo and fiscal fields in `content/items/`, then the Legistar records the brief links), then compare only against that text. A sentence passes only if the source states it, with the same scope, date, status and amount. A proposal can't read as an approval; nothing is computed.
3. **Clean pass is silent.** No message, no PR comment, no line in the brief or the packet. The only trace is one line in that week's fact-check ledger in `research/`: `Claim check: pass (<date time PT>)`.
4. **A claim the sources don't back:** Jay is told, in the task's end message and at the top of the Sunday packet: the sentence as written, the corrected sentence, and the source link with page. A correction the source makes clear is applied on the PR branch, like any fact-check fix; a judgment call is listed, not edited.
5. **Couldn't run** (stalled, timed out, a source wouldn't load, the step was skipped): the brief still moves on. The check never blocks the merge or the publish, and never adds "Needs check" text to the brief. Jay gets one line: "Claim check didn't run for <brief>: <reason>." in the end message or the Sunday packet.

Decisions (Jay, Dec 5, 2026: "continue. i approve all threads."):
1. Facebook: approving the Publish site `production` deployment is Jay's yes for the website, Substack, X **and the Facebook Page**, for that publish. Jay still posts and schedules on Facebook himself.
2. The Mon 7:04 AM Substack + X posting task and the Mon 6 PM / Tue 7 AM retry are retired. Jay schedules the posts; Claude's Mon 9:45 AM live check only reports problems.
3. Perplexity's independent review moves from Tuesday to **Saturday**, before the brief is merged.
4. "San José Asked" goes to the ideas inventory first; it is not a feature yet.
5. Still Jay's alone: the project instructions in his project settings still say "Sun night merge" and the Sunday 6–7 PM window; only he can edit them.
6. Scheduled-task cleanup (Jay, Dec 7, 2026: "Apply all as proposed"): the Fri 7:52 AM agenda-pull fallback and the Mon 3:04 PM posting check are switched off, and the Mon 8:34 AM pre-flight and all OLD/RETIRED tasks are deleted (prompts backed up in the project files, `scheduled-tasks/deleted-task-prompts-2026-12-07.md`). Six scheduled tasks run each week: Thu 8:04 PM agenda pull, Sat 9:51 AM second fact-check, Mon 9:45 AM live check, Wed 1:04 PM results, Thu 9:04 AM results re-check, plus (Jay, Dec 7: "all back") Wed 4:47 PM review: mirror check, a draft corrections PR when the City record contradicts a published brief (merged under "Merging" since Dec 18, 2026), the weekly scorecard in the WORK LOG, and one proposed change. The Fri draft, Sun 10:04 AM packet and Sun 6:37 PM prep tasks stay paused; project threads do that work until Jay turns them back on (their prompts need a rewrite first). The monthly Promised vs. Actual task stays paused until about Jan 5, 2027.

## Usage handoff (Jay, Dec 18, 2026; 92% log, 95% handoff; every Claude run)

So a run cut off by Claude's usage limit leaves a trail:

1. At the start of each run and before each long step, read whatever Claude usage figure is available. If none is, put "usage reading not available" in the run's WORK LOG line.
2. From 92% on, every usage check adds a quick WORK LOG line (the Drive Doc) saying where the run stands. This is mandatory.
3. Near the top (95% or more): save a handoff note to Drive "00 Control/AI Inboxes/Antigravity" (folder id 1XayrZAw4fQ3_BGk3Vtyio1Ih38f1aEP5), named `YYYY-MM-DD__from-claude__<topic>.md`: what was being done, what is finished, what is left, links, and the exact next step. Then stop cleanly. A usage stop is not a stop for Jay: no email, no card.
4. Nothing alerts at an exact percentage, so every multi-step run also ends with a short handoff note there.

## Keep it simple (Jay, Nov 26, 2026)

1. **One brief PR a week.** The only routine PR is the weekly brief. Every other change (fixes, features, tooling, rules) waits for **one batched maintenance PR on the first Sunday of each month**. Exception: a correction to a published brief (AGENTS.md corrections rules) can go anytime.
2. **The feature freeze ended Dec 1, 2026 at 5:28 AM PT.** Claude merges under "Merging" (Dec 6, 2026; widened Dec 18); Jay approves Publish site for new content.
3. **One place for Jay to read:** the Sunday packet email. Other Claude tasks write to the WORK LOG and email Jay only when they stop or need him.
4. **One status file:** `claude/STATUS.md` in the claude.ai Project. The Drive WORK LOG is an automatic log Jay doesn't need to read; the Drive STATUS LOG is retired.
5. **Ideas wait:** new ideas go in the Drive doc "TSJS — Data and ideas inventory" and are reviewed once a month, in Jay's first Sunday session of the month.
- **Claude merges** (Jay, Dec 6, 2026; replaced "no agent merges" from Nov 24). See "Merging" above.
- **Jay's weekly actions, all in his Sunday 6–7 PM session:** an optional take as a PR comment by 6:30 PM. Claude merges the brief PR. He approves the Publish site production deployment Monday at 9:30 AM (Jay, Dec 5, 2026; was Sunday). Since Dec 5, 2026 his steps are no longer limited to the Sunday hour; see "Weekly schedule" above. That approval is his yes for the website, Substack and X. No tool writes his take.

## Canonical domain (Jay, Dec 16, 2026; standing)

- The canonical address is the bare domain **https://thesanjosesource.com**, not www. Canonical tags, `sitemap.xml`, `feed.xml`, `robots.txt`, `og:url`, JSON-LD, in-site links, Substack/X/Facebook links, `LIVE_BASE` and the `production` environment url all use it.
- At the Cloudflare cutover, `www.thesanjosesource.com` gets one 301 Redirect Rule to the same path on the bare domain. Jay sets that rule; agents never touch DNS, the registrar, or Cloudflare settings.
- Do not reopen or recreate PR #94 (www canonicals). It is closed and superseded by this decision.

## Operating rules (Jay, Nov 30, 2026)

- Repo check first: knightingale408/thesanjosesource on main, every run.
- PRs only. Claude merges under "Merging" (Jay, Dec 6, 2026); other agents never merge. No agent releases new content without Jay's Publish site approval; other merges publish on merge (Jay, Dec 7, 2026).
- Every material claim links to the official record: San José Legistar first, then City Clerk.
- Promised vs. Actual tracker is accepted-only: values not yet source-checked stay off the public tracker.
- Public byline is "J Gonzales". Canonical is the bare domain https://thesanjosesource.com (see "Canonical domain", Jay, Dec 16, 2026). No subscriber, follower, or traffic claims.
- No brief numbers in reader-facing text (Jay, Dec 10, 2026); off-schedule posts are "Updates". See "Naming and labels".
- The feature freeze ended Dec 1, 2026 at 5:28 AM PT. Jay approves Publish site for new content (see "Merging").
- Stacked PRs: state merge order in the PR description.
- End every run with a handoff note: PRs opened, merge order, items held and why.
