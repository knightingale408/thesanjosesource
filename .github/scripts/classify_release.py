#!/usr/bin/env python3
"""Decide whether a Publish site run releases new content.

Jay, Dec. 7, 2026: "turn off approval rule, only leave it for release of a
new online content segment not corrections or formatting adjustments."

The run compares the commit it is about to publish with the commit of the
last successful Publish site run. New content, which waits for Jay's
approval in the `release-approval` environment, is any of:

- a new top-level page source in content/ (a brief, an Update or a page
  such as budget-basics.md) that is not marked `draft: true`;
- a content/ page whose `draft: true` line was removed (a draft going
  public);
- a new .html page outside items/ and meetings/ that has no noindex tag,
  or an existing page whose noindex tag was removed.

Record pages (items/, meetings/) from Legistar pulls, corrections, layout,
styling, data and tooling changes are not new content. If no earlier
successful publish can be found, the run counts as new content.

Usage (in the workflow): python3 .github/scripts/classify_release.py
Needs GH_TOKEN (actions: read), GITHUB_REPOSITORY, GITHUB_SHA, GITHUB_RUN_ID.
Writes new_content=true|false to $GITHUB_OUTPUT and reasons to the summary.
"""
import json
import os
import re
import subprocess
import sys
import urllib.request

RECORD_PREFIXES = ("items/", "meetings/")
DRAFT_RE = re.compile(r"^draft:\s*true\s*$", re.MULTILINE | re.IGNORECASE)
NOINDEX_RE = re.compile(r"noindex", re.IGNORECASE)


def is_page_source(path):
    """Top-level content/*.md other than README.md."""
    parts = path.split("/")
    return len(parts) == 2 and parts[0] == "content" and parts[1].endswith(".md") and parts[1] != "README.md"


def front_matter(text):
    if not text.startswith("---"):
        return ""
    end = text.find("\n---", 3)
    return text[:end] if end != -1 else ""


def is_draft(text):
    return bool(text) and bool(DRAFT_RE.search(front_matter(text)))


def is_public_html(path):
    return path.endswith(".html") and not path.startswith(RECORD_PREFIXES) and path != "404.html"


def classify(changes, read_base, read_head):
    """changes: list of (status, path) with status A, M, D or R (path = new path).
    read_base / read_head: functions path -> text ('' if missing).
    Returns a list of reasons; empty means no new content."""
    reasons = []
    for status, path in changes:
        if status == "D":
            continue
        if not (is_page_source(path) or is_public_html(path)):
            continue  # PDFs, data and tooling are never a new content segment
        head = read_head(path)
        base = read_base(path) if status in ("M", "R") else ""
        if is_page_source(path):
            if status in ("A", "R") and not base and not is_draft(head):
                reasons.append(f"new page source: {path}")
            elif base and is_draft(base) and not is_draft(head):
                reasons.append(f"draft going public: {path}")
        elif is_public_html(path):
            if not base and not NOINDEX_RE.search(head):
                reasons.append(f"new page: {path}")
            elif base and NOINDEX_RE.search(base) and not NOINDEX_RE.search(head):
                reasons.append(f"noindex removed: {path}")
    return reasons


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=False)


def show(sha, path):
    # Bytes, decoded leniently: a page with an odd byte must not crash the check.
    r = subprocess.run(["git", "show", f"{sha}:{path}"], capture_output=True, check=False)
    return r.stdout.decode("utf-8", errors="replace") if r.returncode == 0 else ""


def last_published_sha(repo, token, run_id):
    url = (f"https://api.github.com/repos/{repo}/actions/workflows/publish.yml/runs"
           "?branch=main&status=success&per_page=10")
    req = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
    })
    with urllib.request.urlopen(req, timeout=30) as resp:
        runs = json.load(resp).get("workflow_runs", [])
    for run in runs:
        if str(run.get("id")) != str(run_id):
            return run.get("head_sha")
    return None


def write_result(new_content, lines):
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write(f"new_content={'true' if new_content else 'false'}\n")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    text = "\n".join(lines) + "\n"
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(text)
    print(text)


def main():
    repo = os.environ["GITHUB_REPOSITORY"]
    head = os.environ["GITHUB_SHA"]
    token = os.environ.get("GH_TOKEN", "")
    try:
        base = last_published_sha(repo, token, os.environ.get("GITHUB_RUN_ID", ""))
    except Exception as exc:  # network or API failure: fail safe
        base = None
        print(f"Could not read earlier runs: {exc}", file=sys.stderr)

    if not base or git("cat-file", "-e", f"{base}^{{commit}}").returncode != 0:
        write_result(True, ["## Release check", "",
                            "No earlier successful publish found, so this run counts as new content "
                            "and waits for Jay's approval."])
        return

    diff = git("diff", "--name-status", "-M", base, head)
    if diff.returncode != 0:
        write_result(True, ["## Release check", "", f"git diff failed ({diff.stderr.strip()}); waiting for Jay."])
        return

    changes = []
    for line in diff.stdout.splitlines():
        parts = line.split("\t")
        status = parts[0][0]
        changes.append((status, parts[-1]))

    reasons = classify(changes, lambda p: show(base, p), lambda p: show(head, p))
    lines = ["## Release check", "", f"Compared {head[:7]} with the last published commit {base[:7]}.", ""]
    if reasons:
        lines += ["New content, so this run waits for Jay's approval (`release-approval`):", ""]
        lines += [f"- {r}" for r in reasons]
    else:
        lines += ["No new content segment (corrections, formatting, data, record pages or tooling). "
                  "Publishing without the approval step."]
    write_result(bool(reasons), lines)


if __name__ == "__main__":
    main()
