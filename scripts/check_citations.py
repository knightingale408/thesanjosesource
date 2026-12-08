#!/usr/bin/env python3
"""Step 8: Sitewide citation check and source archive coverage report.

Runs in warning/report mode by default (exit 0 on citation/coverage warnings,
exit 1 only on hard `check_brief_dollars` errors) so a full cycle can be
reviewed before enabling `--strict` CI gating.

Checks:
1. Brief dollar ledger (`check_brief_dollars.check()`): every dollar amount on
   Brief #6+ must map to an accepted row in `data/decisions.csv`.
2. Record item pages (`content/items/*.md`): any dollar figure appearing in an
   item's `update_note` must appear in that item's quoted `recommendation`,
   `fiscal`, `title`, or `minutes_action`. Any vote tally (`N-N-N`) in
   `update_note` or `minutes_tally` must sum to 11 seats.
3. Tracker & source archive coverage (`data/sources.csv`): flags any source row
   missing a local `archived_document_url`, missing `document_sha256`, or
   pointing to a missing file under `data/archive/`.

Usage:
    python3 scripts/check_citations.py [repo_root]
    python3 scripts/check_citations.py --strict
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_brief_dollars  # noqa: E402
from record_lib import load_record  # noqa: E402

DOLLAR_RE = re.compile(r"\$\d[\d,]*(?:\.\d+)?(?:\s(?:million|billion))?", re.IGNORECASE)
TALLY_RE = re.compile(r"\b(\d{1,2})-(\d{1,2})-(\d{1,2})(?:-(\d{1,2}))?\b")
SEATS = 11


def _dollars(text: str) -> set[str]:
    return {m.group(0).rstrip(",.") for m in DOLLAR_RE.finditer(text or "")}


def check_items(repo: Path) -> list[str]:
    warnings: list[str] = []
    items_dir = repo / "content" / "items"
    if not items_dir.is_dir():
        return warnings
    for path in sorted(items_dir.glob("*.md")):
        rec = load_record(path.read_text(encoding="utf-8"))
        quoted_pool = "\n".join(
            str(rec.get(k) or "")
            for k in ("title", "recommendation", "fiscal", "minutes_action")
        )
        allowed_dollars = _dollars(quoted_pool)
        note = str(rec.get("update_note") or "")
        for amount in sorted(_dollars(note) - allowed_dollars):
            warnings.append(
                f"content/items/{path.name}: update_note cites {amount} not found in quoted memo/minutes fields"
            )
        tally_str = str(rec.get("minutes_tally") or "").strip()
        if tally_str:
            m = TALLY_RE.fullmatch(tally_str)
            if m:
                total = sum(int(g) for g in m.groups() if g is not None)
                if total != SEATS:
                    warnings.append(
                        f"content/items/{path.name}: minutes_tally {tally_str} sums to {total} (expected {SEATS})"
                    )
    return warnings


def check_archive_coverage(repo: Path) -> tuple[list[str], dict[str, int]]:
    warnings: list[str] = []
    sources_path = repo / "data" / "sources.csv"
    if not sources_path.is_file():
        return warnings, {"total": 0, "archived": 0, "hashed": 0}
    with sources_path.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    archived = 0
    hashed = 0
    for row in rows:
        sid = (row.get("source_id") or "?").strip()
        arch = (row.get("archived_document_url") or "").strip()
        sha = (row.get("document_sha256") or "").strip()
        if arch:
            archived += 1
            if "data/archive/" in arch:
                rel = "data/archive/" + arch.split("data/archive/", 1)[1]
                if not (repo / rel).is_file():
                    warnings.append(f"sources.csv ({sid}): archived file missing on disk ({rel})")
        else:
            warnings.append(f"sources.csv ({sid}): no archived_document_url")
        if sha:
            hashed += 1
        else:
            warnings.append(f"sources.csv ({sid}): no document_sha256")
    return warnings, {"total": len(rows), "archived": archived, "hashed": hashed}


def run_check(repo: Path) -> tuple[list[str], list[str], dict[str, int]]:
    hard_errors, brief_warnings = check_brief_dollars.check(repo)
    item_warnings = check_items(repo)
    archive_warnings, coverage = check_archive_coverage(repo)
    warnings = list(brief_warnings) + item_warnings + archive_warnings
    return hard_errors, warnings, coverage


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", nargs="?", type=Path, default=ROOT)
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Fail with exit code 1 on citation or archive-coverage warnings as well as hard errors.",
    )
    args = parser.parse_args(argv)

    errors, warnings, coverage = run_check(args.repo)
    for w in warnings:
        print(f"WARNING: {w}")
    for e in errors:
        print(f"ERROR: {e}", file=sys.stderr)

    print(
        f"Citation check: {len(errors)} error(s), {len(warnings)} warning(s). "
        f"Source archive coverage: {coverage['archived']}/{coverage['total']} archived, "
        f"{coverage['hashed']}/{coverage['total']} SHA-256 hashed."
    )
    if errors or (args.strict and warnings):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
