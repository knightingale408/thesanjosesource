# Cloudflare cutover checklist

A step-by-step list for moving **thesanjosesource.com** off here.now, on or after **December 12, 2026**. Jay does every domain, DNS, registrar, here.now, and Cloudflare step. Agents do not.

This file is a checklist. It does not change the live host. It does not merge [PR 94](https://github.com/knightingale408/thesanjosesource/pull/94).

Facts below come from this repo and its workflow files as of `main` (`ad53fcd`, merge of PR 85). Anything not in those files is marked **Question for Jay**.

`docs/` is excluded from the site upload (`EXCLUDE_PREFIX` in `.github/scripts/publish.py`). This file will not go live. A merge of this file still starts **Publish site**, because `docs/` is not in `.github/workflows/publish.yml` `paths-ignore`. Jay would then have to approve or reject that `production` deployment. Do not merge this pull request unless that is intended.

---

## Questions for Jay

Answer these before the cutover. The repo does not contain the answers.

**Decided (Jay, Dec 8, 2026): account owner.** knightingale408@gmail.com owns every TSJS account, including the domain and Cloudflare; thesanjosesource@gmail.com is the backup admin. The Cloudflare account was opened under thesanjosesource@gmail.com, so before the domain moves Jay adds knightingale408@gmail.com to that Cloudflare account as a Super Administrator (or changes the account's login email), keeps thesanjosesource@gmail.com as a second Super Administrator, and turns on 2FA for both. The domain transfer then lands in an account knightingale408 controls. Also before Dec 12: rotate the here.now API key (update the `HERENOW_API_KEY` production secret) and trash the old key file in Drive `00 Private Keys`.

1. **DNS copy.** What are the current DNS records for `thesanjosesource.com` and `www.thesanjosesource.com` (type, name, value, TTL), and who is the registrar? There is no DNS zone file in this repo. A `CNAME` path is listed in `EXCLUDE_EXACT` in `.github/scripts/publish.py`, but no `CNAME` file is in the tree.
2. **Cloudflare product.** Which Cloudflare product receives the files (Pages, R2, Workers, or something else)? The repo has no Wrangler config, no `_headers`, no `_redirects`, and no Cloudflare upload step.
3. **GitHub Pages vs Cloudflare.** `README.md` says the domain stays on here.now until it can be transferred (after Dec 12, 2026), and that after that it can point at GitHub Pages directly. PR 94's title says Cloudflare. Which destination is the cutover?
4. **Publish replacement.** Who writes the pull request that stops `.github/scripts/publish.py` from calling `https://here.now/api/v1` and starts uploading to Cloudflare? That change is not in this file and is not in PR 94.
5. **Secrets.** What production-environment secret replaces `HERENOW_API_KEY`? Keep `CF_ANALYTICS_TOKEN` as it is: optional, named in `publish.yml`, not in the repo yet.
6. **here.now after cutover.** Keep the here.now site `smooth-hearth-r7kk` as rollback, or delete it?
7. **This docs merge.** Merging this file starts **Publish site**. Approve that republish, reject it, or add `docs/**` to `paths-ignore` in a later maintenance PR?

---

## What the repo says today

### Live host

| Setting | File | Current value |
|---|---|---|
| Upload API | `.github/scripts/publish.py` | `https://here.now/api/v1` |
| here.now site slug | `.github/scripts/publish.py` | `smooth-hearth-r7kk` |
| Verify URL | `.github/scripts/publish.py` `LIVE_BASE` | `https://thesanjosesource.com/` |
| API key | production environment secret | `HERENOW_API_KEY` |
| GitHub environment | `.github/workflows/publish.yml` | `production`, url `https://thesanjosesource.com/` |
| Required reviewer | comment in `publish.yml` | `knightingale408` |
| Optional analytics | `publish.yml` / `build.py` | `CF_ANALYTICS_TOKEN` (empty = no beacon) |

`README.md`: the live site is https://thesanjosesource.com. This repo is not published through GitHub Pages. After a yes, **all** site files are published to here.now together, then checked byte-identical to the repo.

`AGENTS.md`: merging to `main` starts **Publish site**. It waits for Jay to approve the `production` deployment, then publishes all site files to here.now and checks live = repo byte for byte. Approving that deployment is the yes for the website, Substack, and X. Do not touch the domain, DNS, registrar, here.now settings, Stripe, Substack payments, or repo secrets.

### Canonical and www

`AGENTS.md` (operating rules, Nov 30, 2026): canonical stays https://thesanjosesource.com until the host redirects the bare domain to https://www.thesanjosesource.com.

On `main` today:

- `build.py` and `scripts/render_records.py` set `SITE_BASE = "https://thesanjosesource.com"`
- `robots.txt` sitemap is `https://thesanjosesource.com/sitemap.xml`
- `publish.yml` environment url and `publish.py` `LIVE_BASE` are the bare host

[PR 94](https://github.com/knightingale408/thesanjosesource/pull/94) is open. It switches those canonicals, the sitemap, the feed, `robots.txt`, and in-site links to `https://www.thesanjosesource.com`. It also sets `LIVE_BASE` and the `production` environment url to `https://www.thesanjosesource.com/`. It does **not** change the here.now slug, API, or `HERENOW_API_KEY`. After PR 94, Publish site would still upload to here.now and then verify the www URL.

PR 94's own description: do not merge it while https://www.thesanjosesource.com redirects to the bare domain. Merge it only after the host redirects the bare domain to www.

---

## Order relative to PR 94

Do not merge PR 94 first. The host has to redirect the bare domain to www **before** the repo's canonicals say www.

Suggested order on or after December 12, 2026:

1. Copy the current DNS records (Question 1). Keep that copy for rollback.
2. Point the domain at Cloudflare only after a publish path exists that uploads to Cloudflare and verifies the live URL (Question 4). If DNS points at Cloudflare while `publish.py` still uploads to here.now and verifies `LIVE_BASE`, the byte-identical check will fail: it will fetch whatever `LIVE_BASE` resolves to and compare it to files just sent to here.now.
3. At the host, redirect the bare domain (`https://thesanjosesource.com/…`) to the same path on `https://www.thesanjosesource.com/…`. Confirm the opposite is no longer true (www must not redirect to the bare domain).
4. Then merge [PR 94](https://github.com/knightingale408/thesanjosesource/pull/94). That is when canonical tags, `sitemap.xml`, `feed.xml`, `robots.txt`, `LIVE_BASE`, and the `production` environment url become www.
5. Approve the **Publish site** `production` deployment that the PR 94 merge starts, only after the redirect in step 3 is live. Jay approves. Agents do not.

This docs pull request is not stacked on PR 94. It can sit open until Jay wants the checklist in `main`. It is not a substitute for the publish-target pull request in Question 4.

---

## Step-by-step (on or after Dec 12, 2026)

### 1. Copy current DNS records

**Question for Jay.** The repo has no zone file.

Before changing nameservers or records, copy every record the registrar and here.now show for `thesanjosesource.com` and `www`. At minimum write down type, name, value, and TTL for A, AAAA, CNAME, MX, TXT, and NS. Store that copy off this repo (agents must not commit secrets or registrar logins).

### 2. Change how Publish site talks to the host

Today, after Jay approves `production`, `.github/workflows/publish.yml` runs `python3 build.py` (optional `CF_ANALYTICS_TOKEN`) then `python3 .github/scripts/publish.py` with `HERENOW_API_KEY`. That script:

- Builds a manifest of every tracked file except `EXCLUDE_EXACT` and `EXCLUDE_PREFIX`
- `PUT`s to `https://here.now/api/v1/publish/smooth-hearth-r7kk`
- Finalizes the here.now version
- Fetches each file from `LIVE_BASE` and requires a SHA-256 match

A Cloudflare cutover needs a later pull request that changes at least:

- Upload target (today: here.now API + slug `smooth-hearth-r7kk`)
- Secret (today: `HERENOW_API_KEY` in Settings > Environments > production)
- `LIVE_BASE` (bare host on `main`; www after PR 94)
- `publish.yml` environment `url` (same as `LIVE_BASE`)
- Comments and the step name that still say "here.now"

**Question for Jay:** the replacement upload is not in this repo. Do not flip DNS until that pull request is merged and a publish has verified the new host.

Keep the existing gates: stop unless `github.sha` is current `origin/main`; wait for Jay's `production` approval; publish all site files, never a partial list; live = repo byte for byte; then Lychee against the live sitemap URLs.

`AGENTS.md`: a change to `publish.yml` starts **Publish site** on purpose. A change that only edits `link-check.yml`, `build-check.yml`, `agenda-pull.yml`, or `check_links.py` does not.

### 3. Redirect the bare domain to www

This is a host setting, not a file in the repo. There is no `_redirects` or `_headers` file.

Required by `AGENTS.md` and by PR 94:

- `https://thesanjosesource.com/<path>` → `https://www.thesanjosesource.com/<path>`
- Do **not** merge PR 94 while www still redirects to the bare domain

Confirm before merging PR 94:

- Opening `https://thesanjosesource.com/` lands on `https://www.thesanjosesource.com/`
- Opening `https://thesanjosesource.com/brief/1/` lands on `https://www.thesanjosesource.com/brief/1/`
- `https://www.thesanjosesource.com/` does not bounce back to the bare host
- HTTPS works on both names

**Question for Jay:** 301 or 302, and whether HTTP-to-HTTPS is already on at the registrar/here.now. Not in the repo.

### 4. Merge PR 94 after the redirect is live

PR 94 retargets canonicals and the publish verify URL to www. It still publishes to here.now. If the host move in step 2 is a separate pull request, state merge order in that PR's description (`AGENTS.md` stacked-PR rule).

After PR 94 merges, **Publish site** waits for Jay. Do not approve it until www is the live hostname and the verify URL in that commit (`LIVE_BASE`) resolves to the files just published.

### 5. Check the live site

From the workflow, not extra tooling:

- The publish job must print `VERIFIED: all N live files on <LIVE_BASE> are byte-identical to the repo.`
- The follow-on Lychee step must pass against the sitemap that commit published
- Canonical `<link rel="canonical">` on a built page must match the host that the redirect leaves the reader on

Do not approve a second Publish site run. Do not merge anything else in the same window unless Jay asks.

---

## Rollback

Do this if the live site is wrong, verify fails, or www and the bare domain disagree.

1. Restore the DNS records copied in step 1 so names resolve to here.now again. The here.now slug in the repo is `smooth-hearth-r7kk`. Agents do not change DNS.
2. Leave `HERENOW_API_KEY` in the `production` environment. `publish.py` on `main` still uses it until a replacement upload lands.
3. If PR 94 is already merged and the host no longer redirects bare → www, revert PR 94 (or merge a revert) so `SITE_BASE`, `LIVE_BASE`, and the `production` url are the bare host again. Do not leave www canonicals live while www redirects to the bare domain. That is the rule PR 94 itself states.
4. If a Cloudflare publish-target pull request (Question 4) is merged, revert that too so upload returns to `https://here.now/api/v1/publish/smooth-hearth-r7kk`.
5. Jay approves the **Publish site** `production` deployment for the reverted `main`. Agents do not. Wait until verify succeeds against `LIVE_BASE`.

Do not delete the here.now site until Jay answers Question 6.

---

## What this checklist does not do

- It does not record DNS values (none are in the repo).
- It does not choose a Cloudflare product.
- It does not edit `.github/scripts/publish.py` or `.github/workflows/publish.yml`.
- It does not merge PR 94.
- It does not run or approve **Publish site**.
