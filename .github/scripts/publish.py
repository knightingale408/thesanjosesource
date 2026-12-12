#!/usr/bin/env python3
"""Publish ALL site files from this repo to Cloudflare Pages, then verify the live site.

Run by .github/workflows/publish.yml (after `classify` / `release-approval`).
Never publishes a partial file list. Requires CLOUDFLARE_API_TOKEN and
CLOUDFLARE_ACCOUNT_ID in the `production` environment secrets; secrets never
leave GitHub's secret store and are never printed.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

DEFAULT_PROJECT = "thesanjosesource"
LIVE_BASE = "https://thesanjosesource.com/"

# Repo-only files that are never part of the published website.
EXCLUDE_EXACT = {
    "README.md",
    "AGENTS.md",
    "CLAUDE.md",
    "build.py",
    "check_links.py",
    ".nojekyll",
    ".gitattributes",
    ".gitignore",
    "CNAME",
    "METHODOLOGY.md",
    "DATA_DICTIONARY.md",
    "CONTRIBUTING.md",
    "CORRECTIONS.md",
    "LICENSE.md",
    ".cursorrules",
    "promised-vs-actual.csv",
}
EXCLUDE_PREFIX = (
    ".github/",
    "content/",
    "tools/",
    "research/",
    "data/",
    "schemas/",
    "scripts/",
    "tests/",
    "docs/",
)
# Cloudflare Pages platform config files: uploaded in the deployment bundle,
# consumed by Cloudflare Pages, and intentionally not served over HTTP.
PLATFORM_ONLY = {"_headers", "_redirects"}


def site_files() -> list[str]:
    out = subprocess.run(["git", "ls-files", "-z"], capture_output=True, check=True).stdout
    paths = [p for p in out.decode().split("\0") if p]
    return sorted(
        p for p in paths if p not in EXCLUDE_EXACT and not p.startswith(EXCLUDE_PREFIX)
    )


def verify_files(files: list[str]) -> list[str]:
    """Files from the manifest expected to be served byte-for-byte over HTTP."""
    return [p for p in files if p not in PLATFORM_ONLY]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def stage_site(files: list[str], dest: Path) -> dict[str, bytes]:
    """Copy every published site file into an isolated staging directory."""
    blobs: dict[str, bytes] = {}
    for rel in files:
        data = Path(rel).read_bytes()
        blobs[rel] = data
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return blobs


def deploy_cloudflare_pages(stage_dir: Path, project: str) -> None:
    cmd = [
        "npx",
        "--yes",
        "wrangler@3",
        "pages",
        "deploy",
        str(stage_dir),
        "--project-name",
        project,
        "--branch",
        "main",
        "--commit-dirty=true",
    ]
    print(f"Deploying staged files to Cloudflare Pages project {project!r} (branch 'main')...")
    res = subprocess.run(cmd, check=False)
    if res.returncode != 0:
        sys.exit(f"wrangler pages deploy failed with exit code {res.returncode}")


def verify_live(files: list[str], blobs: dict[str, bytes], live_base: str) -> None:
    """Verify every served file on live_base is byte-identical to the repo."""
    checked = verify_files(files)
    bust = int(time.time())
    for attempt in range(6):
        bad = []
        for p in checked:
            url = (
                live_base
                + ("" if p == "index.html" else p.removesuffix("index.html"))
                + f"?v={bust}-{attempt}"
            )
            req = urllib.request.Request(
                url,
                headers={
                    "Cache-Control": "no-cache",
                    "User-Agent": "Mozilla/5.0 (compatible; thesanjosesource-publish)",
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    live = r.read()
            except Exception as e:
                bad.append(f"{p}: {e}")
                continue
            if sha(live) != sha(blobs[p]):
                bad.append(
                    f"{p}: live hash {sha(live)[:12]} != repo {sha(blobs[p])[:12]}"
                )
        if not bad:
            print(
                f"VERIFIED: all {len(checked)} live files on {live_base} "
                f"are byte-identical to the repo (plus {len(files) - len(checked)} platform config file(s))."
            )
            return
        print(f"Verify attempt {attempt + 1}: {len(bad)} mismatch(es); waiting for caches...")
        time.sleep(20)
    sys.exit("VERIFY FAILED:\n" + "\n".join(bad))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Stage and print the deploy manifest without calling Cloudflare or verifying live.",
    )
    args = parser.parse_args(argv)

    project = (os.environ.get("CF_PAGES_PROJECT") or DEFAULT_PROJECT).strip()
    live_base = (os.environ.get("LIVE_BASE_OVERRIDE") or LIVE_BASE).strip()
    if not live_base.endswith("/"):
        live_base += "/"

    if not args.dry_run:
        missing = [
            name
            for name in ("CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID")
            if not os.environ.get(name)
        ]
        if missing:
            sys.exit(
                f"Missing required secret(s) in Settings > Environments > production: {', '.join(missing)}"
            )

    files = site_files()
    stage_dir = Path(tempfile.mkdtemp(prefix="tsjs-cf-pages-"))
    try:
        blobs = stage_site(files, stage_dir)
        print(
            f"Publishing ALL {len(files)} site files at commit "
            f"{os.environ.get('GITHUB_SHA', '?')[:7]} to Cloudflare Pages ({project}):"
        )
        for p in files:
            tag = " [platform]" if p in PLATFORM_ONLY else ""
            print(f"  {p}  {len(blobs[p])} bytes  {sha(blobs[p])[:12]}{tag}")
        if args.dry_run:
            print(
                f"DRY RUN OK: staged {len(files)} file(s) "
                f"({len(verify_files(files))} HTTP-verified, "
                f"{len(files) - len(verify_files(files))} platform-only)."
            )
            return 0
        deploy_cloudflare_pages(stage_dir, project)
        verify_live(files, blobs, live_base)
    finally:
        shutil.rmtree(stage_dir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
