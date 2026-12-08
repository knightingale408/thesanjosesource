#!/usr/bin/env python3
"""Step 11: Weekly internal Record Watch diff report from data/capture/ledger/.

Reads the append-only Legistar capture ledger and writes a factual Markdown
change report under research/record-watch/<YYYY-MM-DD>.md (repo-only; never
published automatically):

- Newly captured meetings, items, and attachments since `--after`
- Amended/changed records with exact field diffs (e.g., agenda status flips,
  minutes posted, title/recommendation changes)
- Withdrawn/removed items or replaced attachments
- Capture run health (ok / partial / failed)

Usage:
    python3 scripts/record_watch.py
    python3 scripts/record_watch.py --after 2026-12-01 --write
    python3 scripts/record_watch.py --dir data/capture --after 2026-12-01 --out research/record-watch/2026-12-08.md
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import capture_legistar as cap  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def _ensure_synced_store(capture_dir: Path) -> cap.Store:
    store = cap.Store(capture_dir)
    ledger_versions = sum(1 for e in store.iter_ledger() if e.get("t") == "version")
    db_versions = store.db.execute("SELECT COUNT(*) FROM versions").fetchone()[0]
    if ledger_versions != db_versions:
        store.db.close()
        cap.rebuild(capture_dir)
        store = cap.Store(capture_dir)
    return store


def build_report(
    capture_dir: Path,
    *,
    after: str,
    report_date: str,
) -> tuple[str, dict[str, int]]:
    """Build a factual Markdown Record Watch report from the capture ledger."""
    store = _ensure_synced_store(capture_dir)
    try:
        db = store.db
        new_rows = db.execute(
            "SELECT kind, key, captured_at, record FROM versions "
            "WHERE seq = 1 AND captured_at >= ? ORDER BY captured_at, kind, key",
            (after,),
        ).fetchall()
        changed_rows = cap.changes(store, after)
        runs = db.execute(
            "SELECT run_id, finished_at, status, requests, failed_requests, new_versions, error "
            "FROM runs WHERE finished_at >= ? ORDER BY finished_at",
            (after,),
        ).fetchall()
    finally:
        store.db.close()

    new_by_kind: dict[str, list[tuple[str, str, dict]]] = {}
    for kind, key, at, raw in new_rows:
        rec = json.loads(raw) if raw else {}
        new_by_kind.setdefault(kind, []).append((key, at, rec))

    amended = [c for c in changed_rows if not c["changed"].get("_removed")]
    removed = [c for c in changed_rows if c["changed"].get("_removed")]

    counts = {
        "new_total": len(new_rows),
        "amended_total": len(amended),
        "removed_total": len(removed),
        "runs_total": len(runs),
        "runs_failed": sum(1 for r in runs if r[2] == "failed"),
    }

    lines = [
        f"# Record Watch (Internal) — {report_date}",
        "",
        f"- **Window:** captured on or after `{after}`",
        f"- **Capture runs in window:** {counts['runs_total']} ({counts['runs_failed']} failed)",
        f"- **Summary:** {counts['new_total']} new record(s), {counts['amended_total']} amended record(s), {counts['removed_total']} removed record(s).",
        "",
        "## Amended Records (Field Diffs)",
        "",
    ]

    if not amended:
        lines.append("No amended records captured in this window.")
    else:
        for entry in amended:
            changed_keys = ", ".join(sorted(entry["changed"].keys()))
            lines.append(
                f"- **{entry['kind']} `{entry['key']}`** (v{entry['version']}, `{entry['captured_at']}`): "
                f"changed `{changed_keys}`"
            )
            for field, delta in sorted(entry["changed"].items()):
                old_v = str(delta.get("from"))[:100]
                new_v = str(delta.get("to"))[:100]
                lines.append(f"  - `{field}`: `{old_v}` → `{new_v}`")

    lines.extend(["", "## Removed / Withdrawn Records", ""])
    if not removed:
        lines.append("No removed items or attachments in this window.")
    else:
        for entry in removed:
            lines.append(
                f"- **{entry['kind']} `{entry['key']}`** marked removed at `{entry['captured_at']}` (v{entry['version']})."
            )

    lines.extend(["", "## Newly Captured Records", ""])
    if not new_by_kind:
        lines.append("No new records captured in this window.")
    else:
        for kind in sorted(new_by_kind):
            items = new_by_kind[kind]
            lines.append(f"- **{kind}:** {len(items)} new")
            for key, at, rec in items[:10]:
                label = (
                    rec.get("MatterFile")
                    or rec.get("EventDate", "")[:10]
                    or rec.get("MatterAttachmentName")
                    or rec.get("EventItemMatterFile")
                    or ""
                )
                suffix = f" ({label})" if label else ""
                lines.append(f"  - `{key}`{suffix} at `{at}`")
            if len(items) > 10:
                lines.append(f"  - *(+{len(items) - 10} more)*")

    lines.extend(["", "## Capture Runs", ""])
    if not runs:
        lines.append("No capture runs recorded in this window.")
    else:
        lines.append("| Run ID | Finished (UTC) | Status | Requests | Failed | New Versions |")
        lines.append("| --- | --- | --- | ---: | ---: | ---: |")
        for run_id, finished, status, reqs, failed, new_v, _err in runs:
            lines.append(f"| `{run_id}` | `{finished}` | {status} | {reqs} | {failed} | {new_v} |")

    lines.append("")
    return "\n".join(lines), counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", type=Path, default=ROOT / "data" / "capture", help="Capture folder.")
    parser.add_argument(
        "--after",
        default="",
        help="ISO date/timestamp lower bound (default: 7 days ago UTC).",
    )
    parser.add_argument("--write", action="store_true", help="Write report to research/record-watch/<date>.md.")
    parser.add_argument("--out", type=Path, default=None, help="Explicit output path (implies --write).")
    args = parser.parse_args(argv)

    now = datetime.now(timezone.utc)
    today = now.date().isoformat()
    after = args.after or (now - timedelta(days=7)).date().isoformat()

    report, counts = build_report(args.dir, after=after, report_date=today)
    if args.out or args.write:
        out_path = args.out or (ROOT / "research" / "record-watch" / f"{today}.md")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with out_path.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write(report)
        print(f"Wrote {out_path} ({counts['new_total']} new, {counts['amended_total']} amended, {counts['removed_total']} removed).")
    else:
        print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
