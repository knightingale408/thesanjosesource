# When Legistar blocks our scripts

A run stopped with a line like this:

```
BLOCKED: sanjose.legistar.com answered HTTP 403 (Access Denied) twice, 30 s apart, for https://.... Headers sent: User-Agent: Mozilla/5.0. No more requests went to this host in this run. What to do: docs/LEGISTAR-BLOCKED.md
```

That line names the **host** that refused, the **status**, and the **headers we sent**. Our scripts already waited 30 seconds and asked once more with the same headers. They do not try other browser identities, proxies or other tricks to get past a block, and neither should anyone working on this repo. The City decides who can read its servers. If it blocks us, we use the official routes below.

Nothing on the public site changes when a run stops. Record pages keep their last state, and a page whose outcome we could not check stays "Outcome not posted".

## 1. Which host, and is it only us? (2 minutes)

| Host in the BLOCKED line | What it serves | Scripts that need it |
|---|---|---|
| `webapi.legistar.com` | The official Legistar Web API (JSON data) | `capture_legistar.py`, `pull_legistar.py`, `tools/legistar_pull.py`, `tools/check_results.py` |
| `sanjose.legistar.com` | The public website: item and meeting pages, PDFs (`View.ashx`), the ID+GUID link lookup (`gateway.aspx`) | `pull_legistar.py` (links, attachments), `update_minutes.py`, `extract_memos.py`, `tools/legistar_pull.py` (links), capture with `--hash-documents` |
| `legistar.granicus.com` | Attachment PDFs | capture with `--hash-documents` |

Open the same URL in your own browser.

- **The browser fails too:** the City's site is down or blocking everyone. Wait. Scheduled runs try again on their own (the capture every 6 hours). Nothing to fix.
- **The browser works:** the City is refusing automated requests from where the script ran. Go on to step 2.
- **Only that one file fails, in the browser too** (a removed or restricted PDF): it's not a block of us. Note it; the run will keep reporting it until the City fixes or removes the file.

Where it ran matters. GitHub's runners and some cloud machines are refused more often than a home connection. If a scheduled run is blocked, try the same command once from your own computer before deciding the City blocked us everywhere.

## 2. Does the official Web API still answer? (1 minute)

The Web API is the City's published route for automated reading, so it is the first thing to check. From a terminal on your own computer:

```
curl -s -o /dev/null -w "%{http_code}\n" -A "Mozilla/5.0" "https://webapi.legistar.com/v1/sanjose/events?\$top=1"
```

- **200:** the API works. The data runs (capture, agenda pull, results check) can run from your computer. Only the website steps (ID+GUID links, attachments, minutes and memo PDFs) need the browser fallback in step 3.
- **401, or a message that a token is required:** the City has turned on API tokens. Legistar's own help says some clients require a token and to ask that client for its token policy (the Examples page on the Web API's own help site, `webapi.legistar.com/Home/Examples`). Ask the Clerk (step 4). A token goes in the URL as `?token=...`. Keep it out of the repo; store it as a repository secret.
- **403 here too:** both routes refuse scripts. Use step 3 for this week and write to the City (step 4).

Evidence for this route (Dec 13–14, 2026): two verification notes in the Drive AI inbox archive record live Web API reads: `2026-12-13__from-antigravity__cc-26-126-psfss-memo-verification.md` ("live fetch via Legistar Web API + Granicus attachment URLs", Dec 13, about 2 AM PT) and `2026-12-14__from-antigravity__cc-26-127-q1-memo-verification.md` ("live Legistar Web API status check", Dec 14, about 12:45 AM PT). Neither note mentions a token. That suggests the official API was open to plain scripted reads then; the notes don't say where the reads ran, so they don't show whether GitHub's runners are allowed.

## 2b. Legistar's RSS feeds (an alert, not a way around a block)

Legistar's calendar and item pages have RSS buttons (`Feed.ashx?M=...`). Jay suggested using a feed as a trigger. What we know as of Dec 18, 2026:

- The feeds are served by `sanjose.legistar.com`, the same host as the website. If that host blocks scripts, expect the feed to be blocked for scripts too. Not tested yet: this repo's cloud machines can't reach City hosts, so whether a GitHub runner can read the feed is unknown.
- A feed reader that you open yourself (in your browser or email) is still a good **alert**: it tells you a new agenda or minutes posted even while our scheduled runs are blocked. To get the URL, click the RSS button on the [Legistar calendar](https://sanjose.legistar.com/Calendar.aspx) in your browser and copy the address.
- If the feed proves readable from a runner, it can become a trigger for the agenda pull. It must go through `scripts/city_http.py` like every other City request.

## 3. Browser fallback (manual download)

Your browser is a normal reader of a public site, so this is always allowed. Save files outside the repo unless the step says otherwise.

- **Minutes for a meeting:** open the meeting on sanjose.legistar.com, copy the Minutes link (`View.ashx?M=M&ID=...&GUID=...`), save the PDF, then:
  ```
  python3 scripts/update_minutes.py --meeting YYYY-MM-DD --minutes-url "<the View.ashx link>" --minutes-pdf <saved.pdf>
  ```
  Check the dry run, then add `--apply`.
- **A staff memo:** open the item's page, open the attachment named Memorandum, and save it. Quote it by hand on the item file only if you must; `extract_memos.py` will fill it in on the next unblocked run.
- **An item link (ID + GUID):** open the item from the meeting agenda in your browser and copy the address bar. It must be `LegislationDetail.aspx?ID=...&GUID=...` (never the API's MatterId).
- **Vote or action for a brief:** use the minutes or the item page in your browser. An empty field still proves nothing.

## 4. Ask the City for access

Write once, politely, and keep it short. Ask the City Clerk first; the Clerk's office publishes Council agendas and minutes on Legistar and can pass the question to IT.

- City Clerk: city.clerk@sanjoseca.gov, (408) 535-1260, Monday to Friday 8 a.m. to 5 p.m. ([Clerk's page](https://sanjoseca.gov/your-government/appointees/city-clerk))
- If the Clerk points you to IT: the City's Customer Contact Center is (408) 535-3500 ([IT customer service page](https://www.sanjoseca.gov/your-government/departments-offices/information-technology/customer-service)).

Draft (send from the publication's address, signed J Gonzales):

> Subject: Access to the Legistar Web API for a public-records newsletter
>
> Hello,
>
> I publish The San Jose Source, a free newsletter on City Council money decisions that links every claim to Legistar. Since [date], requests to [host] from our small scheduled reader get HTTP 403 "Access Denied". We read only public records (the meeting list, agenda items, votes and attachments), on a schedule of every six hours, one request at a time.
>
> Is there a preferred way for us to read this data, such as a Web API token or a contact address you'd like us to put in our requests? We're glad to follow whatever limits you set.
>
> Thank you,
> J Gonzales

Keep the email about access. Don't name the tools we use (AGENTS.md, "Operational conduct stays private").

## 5. After it's fixed

- If the City gives a token or asks for a specific User-Agent or contact header, change it in **one place**: `scripts/city_http.py`. Every Legistar script in `scripts/` and `tools/` reads its headers from there; a test fails if one sets its own. (`check_links.py`, the link checker, keeps its own User-Agent and counts 403 as reachable.)
- Run `python3 scripts/capture_legistar.py --status` (or check `data/capture/status.json` on the data branch) and confirm the next run is `success` or `no_change`.
- Note the dates of the block in the WORK LOG, so a gap in the capture ledger has an explanation.

## How the stop works

- `scripts/city_http.py` treats HTTP 401 and 403 as a block. It doesn't read the page body; the CDN's "Access Denied" page we saw in December came with a 403.
- One retry after 30 seconds with the same headers, then the BLOCKED line and a stop (exit status 1). After a host refuses twice, later requests to it in the same run stop at once without asking again. The capture is the exception: it keeps going on other hosts, logs each skipped call, and still ends `blocked`.
- The block is a `SystemExit`, so loops that catch ordinary errors can't turn it into a quiet partial result.
- The capture keeps what it already saved, records the run as `blocked` (exit 4) whenever any call was refused, and the workflow turns red with the BLOCKED line as its error. A blocked run never counts as a check of the record.
