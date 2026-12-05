# Cloudflare Pages cutover runbook (on or after Dec. 12, 2026)

Step-by-step guide for moving **thesanjosesource.com** from **here.now** (`smooth-hearth-r7kk`) to **Cloudflare Pages** on or after **December 12, 2026**. Jay performs every DNS, registrar, Cloudflare dashboard, secret, merge, and deployment-approval step. Agents do not.

---

## What this branch changes in the repo

- **`.github/scripts/publish.py`:** Stages ONLY published site files (preserving the exact `EXCLUDE_EXACT` and `EXCLUDE_PREFIX` filters), deploys them atomically to Cloudflare Pages via `wrangler pages deploy`, and verifies every served file on `LIVE_BASE` is SHA-256 byte-identical to the repo (skipping Cloudflare platform-only files `_headers` / `_redirects` during the HTTP fetch loop).
- **`.github/workflows/publish.yml`:** Keeps every approval gate (`on-current-main`, `environment: production` with reviewer `knightingale408`, post-publish Lychee live-sitemap check), swaps `HERENOW_API_KEY` for `CLOUDFLARE_API_TOKEN` + `CLOUDFLARE_ACCOUNT_ID` (+ optional `CF_PAGES_PROJECT` variable, default `thesanjosesource`), adds Node 20 for Wrangler, adds `docs/**` to `paths-ignore`, and aligns Lychee's per-host throttle with `link-check.yml`.
- **`_headers`:** Adds Cloudflare Pages security and cache headers (`Strict-Transport-Security`, `Content-Security-Policy`, `Referrer-Policy`, `Permissions-Policy`, `X-Content-Type-Options`, `X-Frame-Options`, and sensible `Cache-Control` rules for static assets vs. HTML).
- **Canonical URL stays bare (`https://thesanjosesource.com`) in this PR:** Per `AGENTS.md`, canonicals and `LIVE_BASE` stay on the bare host until the bare → `www` redirect is live on Cloudflare.

---

## Pre-cutover checklist (before merging this PR)

Do these in order on or after **December 12, 2026**:

### 1. Back up current DNS records (off-repo)
Copy every DNS record currently set at your registrar / here.now for `thesanjosesource.com` and `www` (`A`, `AAAA`, `CNAME`, `MX`, `TXT`, `NS`, TTL). Save them in your password manager or local notes (never commit DNS or secrets to git).

### 2. Create the Cloudflare Pages project (Direct Upload — NOT Git auto-deploy)
1. In the Cloudflare dashboard: **Workers & Pages → Create → Pages → Direct Upload**.
2. Name the project **`thesanjosesource`** (or set a custom name in GitHub environment variable `CF_PAGES_PROJECT`).
3. **Important:** Do **not** connect Cloudflare's automatic GitHub Pages integration. Deploying exclusively through `.github/workflows/publish.yml` ensures nothing ever goes public without Jay's `production` approval click.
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
3. Optional: keep `HERENOW_API_KEY` until cutover is confirmed stable (for easy rollback), and add `CF_ANALYTICS_TOKEN` whenever you want Cloudflare Web Analytics enabled.

---

## Cutover sequence (Dec. 12, 2026)

1. **Attach custom domains in Cloudflare Pages:**
   - In Cloudflare Pages → `thesanjosesource` → **Custom domains**, add both `thesanjosesource.com` and `www.thesanjosesource.com`.
   - Point DNS / nameservers to Cloudflare and wait until SSL shows **Active** on both hostnames.
2. **Merge this PR (`cloudflare-pages-cutover`) into `main`.**
   - `Publish site` will start and pause waiting for Jay's `production` approval.
3. **Approve the `Publish site` deployment.**
   - Confirm the workflow logs print:
     `VERIFIED: all N live files on https://thesanjosesource.com/ are byte-identical to the repo`
   - Confirm the follow-on Lychee live link check passes.
   - Verify headers on `https://thesanjosesource.com/` show `strict-transport-security`, `content-security-policy`, and `permissions-policy: camera=(), microphone=(), geolocation=(), interest-cohort=()`.
4. **Switch bare → `www` redirect (only after step 3 is green):**
   - In Cloudflare Dashboard → **Rules → Redirect Rules → Create rule**:
     - **When incoming requests match:** Hostname equals `thesanjosesource.com`
     - **Then:** Dynamic redirect, `concat("https://www.thesanjosesource.com", http.request.uri.path)`, Status code **`301`**, Preserve query string: **ON**.
   - Test that `https://thesanjosesource.com/` and `https://thesanjosesource.com/brief/1/` both 301-redirect to `https://www.thesanjosesource.com/...` with no redirect loop.
5. **Flip canonicals to `www`:**
   - **Note on PR #94:** PR #94 was created Nov. 30 before PR #107 added 42 record pages (`items/` and `meetings/`). Rather than force-merging stale PR #94, rebase/regenerate canonicals cleanly against `main` (updating `SITE_BASE`, `LIVE_BASE`, `publish.yml` environment URL, `robots.txt`, `sitemap.xml`, `feed.xml`, and rebuilt HTML) and merge after step 4 is confirmed live.
   - Approve the final `Publish site` deployment and verify `LIVE_BASE = https://www.thesanjosesource.com/` passes byte-for-byte.

---

## Rollback

If live verification fails or DNS/redirects misbehave:
1. Restore the backed-up DNS records from step 1 so `thesanjosesource.com` points back at here.now (`smooth-hearth-r7kk`).
2. Revert this PR (and any `www`-canonical PR if already merged) on `main`, so `.github/scripts/publish.py` resumes uploading to here.now using `HERENOW_API_KEY`.
3. Approve the reverted `Publish site` deployment and wait for `VERIFIED`.
4. Keep the here.now site (`smooth-hearth-r7kk`) intact for at least 7 days after cutover before deleting it.
