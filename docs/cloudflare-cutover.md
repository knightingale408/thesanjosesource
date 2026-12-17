# Cloudflare Pages cutover runbook (on or after Dec. 12, 2026)

Step-by-step guide for moving **thesanjosesource.com** from **here.now** (`smooth-hearth-r7kk`) to **Cloudflare Pages** on or after **December 12, 2026**. Jay performs every DNS, registrar, Cloudflare dashboard, secret, merge, and deployment-approval step. Agents do not.

---

## Account ownership & pre-cutover key hygiene (Decided Jay, Dec. 8, 2026)

- **Account owner:** `knightingale408@gmail.com` owns every TSJS account, including the domain and Cloudflare; `thesanjosesource@gmail.com` is the backup admin.
- **Before moving the domain:** Cloudflare was opened under `thesanjosesource@gmail.com`, so add `knightingale408@gmail.com` to that Cloudflare account as a **Super Administrator** (or change the account's login email), keep `thesanjosesource@gmail.com` as a second Super Administrator, and turn on **2FA for both**. The domain move then lands in an account `knightingale408` controls.
- **Before Dec. 12:** Rotate the here.now API key (update the `HERENOW_API_KEY` production secret) and trash the old key file in Drive `00 Private Keys`.

---

## What this branch changes in the repo

- **`.github/scripts/publish.py`:** Stages ONLY published site files (preserving `EXCLUDE_EXACT` including `LICENSE.md` and `EXCLUDE_PREFIX`), deploys them atomically to Cloudflare Pages via `wrangler pages deploy`, and verifies every served file on `LIVE_BASE` is SHA-256 byte-identical to the repo (skipping Cloudflare platform-only files `_headers` / `_redirects` during the HTTP fetch loop).
- **`.github/workflows/publish.yml`:** Preserves `on-current-main`, `classify` (`classify_release.py`), `release-approval` (new-content gate for `knightingale408`), `production` secrets environment, and the post-publish Lychee live-sitemap check (with Legistar hosts excluded); swaps `HERENOW_API_KEY` for `CLOUDFLARE_API_TOKEN` + `CLOUDFLARE_ACCOUNT_ID` (+ optional `CF_PAGES_PROJECT` variable, default `thesanjosesource`), adds Node 20 for Wrangler, and adds `docs/**` to `paths-ignore`.
- **`_headers`:** Adds Cloudflare Pages security and cache headers (`Strict-Transport-Security`, `Content-Security-Policy`, `Referrer-Policy`, `Permissions-Policy`, `X-Content-Type-Options`, `X-Frame-Options`, and sensible `Cache-Control` rules for static assets vs. HTML).
- **Canonical URL is the bare domain (`https://thesanjosesource.com`), permanently (Jay, Dec. 16, 2026; `AGENTS.md` "Canonical domain"):** canonicals, sitemap, feed and `LIVE_BASE` stay on the bare host. `www` redirects to it.

---

## Pre-cutover checklist (complete BEFORE merging this PR)

> **Important:** Because this PR changes tooling/headers (not a new content segment), `classify` will allow `publish` to run straight away when you merge. Finish steps 1–4 and attach the custom domains **before** clicking Merge.

Do these in order on or after **December 12, 2026**:

### 1. Back up current DNS records (off-repo)
Copy every DNS record currently set at your registrar (Name.com) / here.now for `thesanjosesource.com` and `www` (`A`, `AAAA`, `CNAME`, `MX`, `TXT`, `NS`, TTL) — including your Google Search Console verification TXT record (`google-site-verification=yFrkyJcX-dXoVW4xrHwhZv3lw_ZfraSwS0EwB-fbh4g`). Save them in your password manager or local notes (never commit DNS or secrets to git).

### 2. Create the Cloudflare Pages project (Direct Upload — NOT Git auto-deploy)
1. In the Cloudflare dashboard: **Workers & Pages → Create → Pages → Direct Upload**.
2. Name the project **`thesanjosesource`** (or set a custom name in GitHub environment variable `CF_PAGES_PROJECT`).
3. **Important:** Do **not** connect Cloudflare's automatic GitHub Pages integration. Deploying exclusively through `.github/workflows/publish.yml` ensures every release flows through `classify`, `release-approval` (for new content), and SHA-256 live verification.
4. Upload any tiny placeholder file once if Cloudflare requires an initial deployment to finish project creation.

### 3. Disable Cloudflare HTML rewriters (CRITICAL for byte-identical verification)
In your Cloudflare dashboard for the **`thesanjosesource.com`** zone:
- **Scrape Shield → Email Address Obfuscation: OFF**  
  *(Cloudflare turns this ON by default. If left on, Cloudflare rewrites `thesanjosesource@gmail.com` in every HTML page, which will fail the SHA-256 byte-identical check.)*
- **Speed → Optimization → Content Optimization → Rocket Loader: OFF**
- **Auto Minify (HTML/CSS/JS): OFF** (if visible on your plan)
- **SSL/TLS → Overview:** Full (strict); **Always Use HTTPS: ON**.

### 4. Add production secrets in GitHub
In GitHub: **Settings → Environments → `production`**:
1. Add secret **`CLOUDFLARE_API_TOKEN`**:
   - Create a custom API token in Cloudflare (**My Profile → API Tokens → Create Token → Custom token**) with **Account → Cloudflare Pages → Edit** scoped to your account.
2. Add secret **`CLOUDFLARE_ACCOUNT_ID`**:
   - Copy your 32-character Account ID from the Cloudflare dashboard sidebar.
3. Add **`CF_ANALYTICS_TOKEN`** (from Cloudflare → Analytics & Logs → Web Analytics) so cookie-free analytics starts immediately.
4. Keep **`HERENOW_API_KEY`** until cutover is confirmed stable (for easy rollback).

---

## Cutover sequence (Dec. 12, 2026)

1. **Attach custom domains in Cloudflare Pages:**
   - Ensure the Google Search Console TXT record (`google-site-verification=yFrkyJcX-dXoVW4xrHwhZv3lw_ZfraSwS0EwB-fbh4g`) is present in Cloudflare DNS.
   - In Cloudflare Pages → `thesanjosesource` → **Custom domains**, add both `thesanjosesource.com` and `www.thesanjosesource.com`.
   - Point DNS / nameservers to Cloudflare and wait until SSL shows **Active** on both hostnames.
2. **Merge this PR (`claude/cloudflare-cutover-dec12`) into `main`.**
   - `Publish site` will run automatically (or pause at `release-approval` if any unreleased new content is queued).
3. **Verify the `Publish site` run:**
   - Confirm the workflow logs print:
     `VERIFIED: all N live files on https://thesanjosesource.com/ are byte-identical to the repo`
   - Confirm the follow-on Lychee live link check passes.
   - Verify headers on `https://thesanjosesource.com/` show `strict-transport-security`, `content-security-policy`, and `permissions-policy: camera=(), microphone=(), geolocation=(), interest-cohort=()`.
4. **Redirect `www` to the bare domain (Jay, Dec. 16, 2026):**
   - Only after step 3 is green: add one Cloudflare 301 Redirect Rule from `www.thesanjosesource.com/*` to `https://thesanjosesource.com/${1}` (keep the path and query string).
   - Check: `https://www.thesanjosesource.com/brief/1/` lands on `https://thesanjosesource.com/brief/1/` with a 301, and `https://thesanjosesource.com/` returns 200 with no redirect (no loop).
   - Canonicals do not change. Do not reopen PR #94 (www canonicals); it is superseded.

---

## Rollback

If live verification fails or DNS/redirects misbehave:
1. Restore the backed-up DNS records from step 1 so `thesanjosesource.com` points back at here.now (`smooth-hearth-r7kk`).
2. Revert this PR on `main`, so `.github/scripts/publish.py` resumes uploading to here.now using `HERENOW_API_KEY`.
3. Confirm the reverted `Publish site` run prints `VERIFIED`.
4. Keep the here.now site (`smooth-hearth-r7kk`) intact for at least 7 days after cutover before deleting it.
