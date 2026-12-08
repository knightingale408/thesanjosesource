#!/usr/bin/env python3
"""1-second offline cross-check of site Legistar links against data/capture/ledger/.

Replaces slow/blocked third-party HTML scraping of sanjose.legistar.com in CI with
fast deterministic verification against the captured Legistar ledger:

1. Every Legistar URL across HTML and content Markdown passes website ID+GUID
   format rules (via check_links.legistar_format_errors).
2. Anti-API-ID guard: catches any LegislationDetail.aspx?ID=<N> or
   MeetingDetail.aspx?ID=<N> that accidentally plugged in an API MatterId or
   EventId from the capture ledger instead of a website InSite ID.
3. Cross-page GUID consistency: if the same Legistar page type + ID appears on
   multiple pages, every occurrence must carry the identical GUID.
4. Ledger coverage check: verifies every content/meetings/<date>.md and
   content/items/<file>.md maps to a captured event / matter in
   data/capture/ledger/*.ndjson (reported as warnings if a meeting predates
   ledger capture).

Usage:
    python3 scripts/check_ledger_links.py [repo_root]
    python3 scripts/check_ledger_links.py --strict
"""

from __future__ import annotations

import argparse
import html as html_lib
import json
import re
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from check_links import legistar_format_errors  # noqa: E402
from record_lib import load_record  # noqa: E402

URL_RE = re.compile(r"https?://[^\s\"'<>)\]]+")
SKIP_DIRS = {".git", "data", "tests", "research", "scripts", "tools", "docs", ".github"}


def load_ledger_index(repo: Path) -> dict[str, set[str]]:
    """Read data/capture/ledger/*.ndjson into fast lookup sets."""
    ledger_dir = repo / "data" / "capture" / "ledger"
    index: dict[str, set[str]] = {
        "event_dates": set(),
        "event_ids": set(),
        "matter_files": set(),
        "matter_ids": set(),
        "attachment_ids": set(),
        "agenda_urls": set(),
    }
    if not ledger_dir.is_dir():
        return index
    for ndjson in sorted(ledger_dir.glob("*.ndjson")):
        for line in ndjson.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            entry = json.loads(line)
            if entry.get("t") != "version" or entry.get("removed"):
                continue
            kind = entry.get("kind")
            rec = entry.get("record") or {}
            if kind == "event":
                edate = str(rec.get("EventDate") or "")[:10]
                if edate:
                    index["event_dates"].add(edate)
                if rec.get("EventId") is not None:
                    index["event_ids"].add(str(rec["EventId"]))
                if rec.get("EventAgendaFile"):
                    index["agenda_urls"].add(str(rec["EventAgendaFile"]).strip())
            elif kind == "matter":
                if rec.get("MatterFile"):
                    index["matter_files"].add(str(rec["MatterFile"]).strip())
                if rec.get("MatterId") is not None:
                    index["matter_ids"].add(str(rec["MatterId"]))
            elif kind == "eventitem":
                if rec.get("EventItemMatterFile"):
                    index["matter_files"].add(str(rec["EventItemMatterFile"]).strip())
                if rec.get("EventItemMatterId") is not None:
                    index["matter_ids"].add(str(rec["EventItemMatterId"]))
            elif kind == "attachment":
                if rec.get("MatterAttachmentId") is not None:
                    index["attachment_ids"].add(str(rec["MatterAttachmentId"]))
    return index


def iter_site_files(repo: Path) -> list[Path]:
    files: list[Path] = []
    for path in sorted(repo.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(repo)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        if path.suffix.lower() in {".html", ".md"}:
            files.append(path)
    return files


def check_repo(repo: Path) -> tuple[list[str], list[str], dict[str, int]]:
    """Run offline Legistar ledger cross-check. Returns (errors, warnings, stats)."""
    ledger = load_ledger_index(repo)
    errors: list[str] = []
    warnings: list[str] = []

    seen_guid_by_key: dict[tuple[str, str], tuple[str, str]] = {}
    legistar_urls_checked = 0

    for path in iter_site_files(repo):
        rel = path.relative_to(repo).as_posix()
        text = path.read_text(encoding="utf-8", errors="replace")
        for raw_url in URL_RE.findall(text):
            url = html_lib.unescape(raw_url).rstrip(".,;:")
            parsed = urllib.parse.urlparse(url)
            host = parsed.netloc.lower()
            if "legistar" not in host:
                continue
            legistar_urls_checked += 1

            for problem in legistar_format_errors(url):
                errors.append(f"{rel}: {problem} ({url})")

            page = Path(parsed.path).name.lower()
            qs = {k.lower(): v[0] for k, v in urllib.parse.parse_qs(parsed.query).items() if v}
            item_id = qs.get("id", "").strip()
            guid = qs.get("guid", "").strip().upper()

            # Anti-API-ID guard: website InSite IDs must never collide with API EventId/MatterId.
            if page == "legislationdetail.aspx" and item_id and item_id in ledger["matter_ids"]:
                errors.append(
                    f"{rel}: LegislationDetail.aspx uses API MatterId={item_id} instead of website ID ({url})"
                )
            if page == "meetingdetail.aspx" and item_id and item_id in ledger["event_ids"]:
                errors.append(
                    f"{rel}: MeetingDetail.aspx uses API EventId={item_id} instead of website ID ({url})"
                )

            # Cross-page GUID consistency for the same page + ID.
            if page in {"legislationdetail.aspx", "meetingdetail.aspx", "view.ashx"} and item_id and guid:
                m_param = qs.get("m", "").upper() if page == "view.ashx" else ""
                key = (f"{page}:{m_param}", item_id)
                prev = seen_guid_by_key.get(key)
                if prev is None:
                    seen_guid_by_key[key] = (guid, rel)
                elif prev[0] != guid:
                    errors.append(
                        f"{rel}: GUID mismatch for {page} ID={item_id} "
                        f"({guid} vs {prev[0]} in {prev[1]})"
                    )

    # Verify record pages exist in the captured ledger.
    meetings_checked = 0
    meetings_in_ledger = 0
    meetings_dir = repo / "content" / "meetings"
    if meetings_dir.is_dir():
        for p in sorted(meetings_dir.glob("*.md")):
            rec = load_record(p.read_text(encoding="utf-8"))
            mdate = str(rec.get("date") or p.stem)
            meetings_checked += 1
            if mdate in ledger["event_dates"]:
                meetings_in_ledger += 1
            elif ledger["event_dates"]:
                warnings.append(f"content/meetings/{p.name}: date {mdate} not yet in data/capture/ledger/")

    items_checked = 0
    items_in_ledger = 0
    items_dir = repo / "content" / "items"
    if items_dir.is_dir():
        for p in sorted(items_dir.glob("*.md")):
            rec = load_record(p.read_text(encoding="utf-8"))
            file_no = str(rec.get("file") or p.stem).strip()
            items_checked += 1
            if file_no in ledger["matter_files"]:
                items_in_ledger += 1
            elif ledger["matter_files"]:
                warnings.append(f"content/items/{p.name}: file {file_no} not yet in data/capture/ledger/")

    stats = {
        "legistar_urls_checked": legistar_urls_checked,
        "unique_legistar_ids": len(seen_guid_by_key),
        "meetings_in_ledger": meetings_in_ledger,
        "meetings_total": meetings_checked,
        "items_in_ledger": items_in_ledger,
        "items_total": items_checked,
    }
    return errors, warnings, stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", nargs="?", type=Path, default=ROOT)
    parser.add_argument("--strict", action="store_true", help="Exit 1 on warnings as well as errors.")
    args = parser.parse_args(argv)

    errors, warnings, stats = check_repo(args.repo)
    for w in warnings:
        print(f"WARNING: {w}")
    for e in errors:
        print(f"ERROR: {e}", file=sys.stderr)

    print(
        f"Ledger link check: {stats['legistar_urls_checked']} Legistar URL(s) "
        f"({stats['unique_legistar_ids']} unique IDs), "
        f"{stats['meetings_in_ledger']}/{stats['meetings_total']} meetings and "
        f"{stats['items_in_ledger']}/{stats['items_total']} items matched in capture ledger; "
        f"{len(errors)} error(s), {len(warnings)} warning(s)."
    )
    if errors or (args.strict and warnings):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
