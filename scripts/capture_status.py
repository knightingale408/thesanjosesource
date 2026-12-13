#!/usr/bin/env python3
"""Summarize the Legistar capture ledger for each item page.

Reads the hash-chained ledger written by scripts/capture_legistar.py and
writes data/capture/item-status.json: for every file number that has an
item page (content/items/<file>.md), when The San Jose Source first captured
the City's record, when a successful capture run last covered its meeting,
and the dates on which a later capture saw the record, its attachment list or
its agenda item differ from the earlier copy.

It reports only what the ledger shows. It does not read PDFs, does not say
what changed in meaning, and treats a missing record as "not captured".

The scheduled capture commits the ledger to the branch data/legistar-capture,
not to main. Read it from there:

  git fetch origin data/legistar-capture
  python3 scripts/capture_status.py --ref origin/data/legistar-capture

or from a folder of ledger files:

  python3 scripts/capture_status.py --ledger-dir data/capture/ledger

Commit the updated data/capture/item-status.json and run build.py.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "capture" / "item-status.json"
# Run states that count as a check of the record (see capture_legistar.py).
# "ok" is the pre-Dec 12, 2026 label; partial, blocked and failed never count.
HEALTHY = frozenset({"success", "no_change", "ok"})
ITEMS = ROOT / "content" / "items"

# Pacific time without a tz database: PST is UTC-8, PDT is UTC-7.
def pacific_date(iso_utc: str) -> str:
    dt = datetime.fromisoformat(iso_utc.replace("Z", "+00:00")).astimezone(timezone.utc)
    year = dt.year
    # DST: second Sunday in March 10:00 UTC to first Sunday in November 09:00 UTC.
    def nth_sunday(month: int, n: int) -> date:
        d = date(year, month, 1)
        d += timedelta(days=(6 - d.weekday()) % 7)
        return d + timedelta(weeks=n - 1)
    dst_start = datetime.combine(nth_sunday(3, 2), datetime.min.time(), timezone.utc) + timedelta(hours=10)
    dst_end = datetime.combine(nth_sunday(11, 1), datetime.min.time(), timezone.utc) + timedelta(hours=9)
    offset = -7 if dst_start <= dt < dst_end else -8
    return (dt + timedelta(hours=offset)).date().isoformat()


def read_ledger_lines(ref: str, ledger_dir: str) -> list[str]:
    if ref:
        names = subprocess.run(
            ["git", "ls-tree", "-r", "--name-only", ref, "--", "data/capture/ledger"],
            cwd=ROOT, capture_output=True, text=True, check=True,
        ).stdout.split()
        lines: list[str] = []
        for name in sorted(n for n in names if n.endswith(".ndjson")):
            text = subprocess.run(
                ["git", "show", f"{ref}:{name}"], cwd=ROOT, capture_output=True, text=True, check=True
            ).stdout
            lines.extend(text.splitlines())
        return lines
    folder = Path(ledger_dir)
    lines = []
    for path in sorted(folder.glob("*.ndjson")):
        lines.extend(path.read_text(encoding="utf-8").splitlines())
    return lines


FRONT = re.compile(r'^(file|meeting):\s*"?([^"\n]*)"?\s*$', re.MULTILINE)


def item_meetings() -> dict[str, str]:
    out: dict[str, str] = {}
    for path in sorted(ITEMS.glob("*.md")):
        head = path.read_text(encoding="utf-8").split("\n---", 1)[0]
        fields = dict(FRONT.findall(head))
        if fields.get("file"):
            out[fields["file"]] = fields.get("meeting", "")
    return out


# Fields that change when Legistar reorders or re-saves a record without
# changing what it says. A copy that differs only in these is not reported.
HOUSEKEEPING = re.compile(r"(RowVersion|LastModifiedUtc|AgendaSequence|MinutesSequence|AttachmentSort)$")
FIELD_LABELS = {
    "MatterTitle": "title",
    "MatterName": "name",
    "MatterStatusName": "status",
    "MatterAttachmentName": "attachment name",
    "MatterAttachmentHyperlink": "attachment file",
    "MatterAttachmentFileName": "attachment file",
    "EventItemTitle": "agenda title",
    "EventItemAgendaNumber": "agenda number",
    "EventItemActionName": "action",
    "EventItemActionText": "action",
    "EventItemPassedFlagName": "action",
    "EventItemMinutesNote": "minutes note",
    "EventItemAgendaNote": "agenda note",
}


def attachment_name(rec: dict | None) -> str:
    return str((rec or {}).get("MatterAttachmentName") or "").strip()


def describe_change(kind: str, before: dict | None, after: dict | None) -> set[str]:
    if after is None:
        name = attachment_name(before)
        if kind == "attachment":
            return {f"attachment removed: \u201c{name}\u201d" if name else "attachment removed"}
        return {"record removed"}
    if before is None:
        name = attachment_name(after)
        if kind == "attachment":
            return {f"attachment added: \u201c{name}\u201d" if name else "attachment added"}
        return {"record appeared"}
    fields = {f for f in set(before) | set(after) if before.get(f) != after.get(f)}
    fields = {f for f in fields if not HOUSEKEEPING.search(f)}
    out = set()
    for f in fields:
        if f == "MatterAttachmentName":
            old, new = attachment_name(before), attachment_name(after)
            if new:
                out.add(f"attachment renamed: \u201c{old}\u201d to \u201c{new}\u201d")
            else:
                out.add(f"attachment \u201c{old}\u201d no longer has a name")
        else:
            out.add(FIELD_LABELS.get(f, "other details") + " changed")
    return out


def summarize(lines: list[str], meetings: dict[str, str]) -> dict:
    versions: list[dict] = []
    runs: list[dict] = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        entry = json.loads(line)
        if entry.get("t") == "run":
            runs.append(entry)
        elif entry.get("t") == "version":
            versions.append(entry)

    # matter id -> file number, from matter records and agenda items
    file_of: dict[str, str] = {}
    for v in versions:
        rec = v.get("record") or {}
        if not isinstance(rec, dict):
            continue
        if v.get("kind") == "matter" and rec.get("MatterFile"):
            file_of[str(v["key"])] = str(rec["MatterFile"])
        elif v.get("kind") == "eventitem" and rec.get("EventItemMatterId") and rec.get("EventItemMatterFile"):
            file_of.setdefault(str(rec["EventItemMatterId"]), str(rec["EventItemMatterFile"]))

    # group the versions that belong to each file
    by_file: dict[str, list[tuple[str, str, str, dict]]] = {}
    for v in versions:
        kind = v.get("kind")
        rec = v.get("record") or {}
        if kind == "matter":
            mid = str(v.get("key"))
        elif kind == "attachment":
            mid = str(v.get("parent"))
        elif kind == "eventitem" and isinstance(rec, dict):
            mid = str(rec.get("EventItemMatterId") or "")
        else:
            continue
        file_number = file_of.get(mid)
        if not file_number or file_number not in meetings:
            continue
        by_file.setdefault(file_number, []).append(
            (str(v["captured_at"]), str(kind), str(v.get("key")), rec if isinstance(rec, dict) else None)
        )

    ok_runs = []
    for run in runs:
        if run.get("status") not in HEALTHY:
            continue
        args = run.get("args") or {}
        if isinstance(args, str):
            try:
                args = json.loads(args.replace("'", '"').replace("False", "false").replace("True", "true"))
            except json.JSONDecodeError:
                args = {}
        ok_runs.append((str(run["captured_at"]), str(args.get("since", "")), str(args.get("until", ""))))

    result: dict[str, dict] = {}
    for file_number, rows in sorted(by_file.items()):
        rows.sort(key=lambda r: r[0])
        first = rows[0][0]
        first_day = pacific_date(first)
        last: dict[tuple[str, str], dict | None] = {}
        change_days: dict[str, set[str]] = {}
        for captured_at, kind, key, rec in rows:
            ident = (kind, key)
            day = pacific_date(captured_at)
            what: set[str] = set()
            if ident in last:
                what = describe_change(kind, last[ident], rec)
            elif day != first_day:
                # first seen after the first capture day
                what = describe_change(kind, None, rec) if kind == "attachment" else {
                    "listed on another agenda" if kind == "eventitem" else "record appeared"}
            last[ident] = rec
            if what:
                change_days.setdefault(day, set()).update(what)
        meeting = meetings.get(file_number, "")
        last_checked = ""
        for captured_at, since, until in ok_runs:
            if meeting and since <= meeting <= until and captured_at > last_checked:
                last_checked = captured_at
        result[file_number] = {
            "first_captured": pacific_date(first),
            "last_checked": pacific_date(last_checked) if last_checked else "",
            "changes": [
                {"date": day, "what": sorted(what)} for day, what in sorted(change_days.items())
            ],
        }
    return result


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--ref", default="", help="git ref holding data/capture/ledger (e.g. origin/data/legistar-capture)")
    p.add_argument("--ledger-dir", default=str(ROOT / "data" / "capture" / "ledger"))
    p.add_argument("--out", default=str(OUT))
    args = p.parse_args(argv)
    lines = read_ledger_lines(args.ref, args.ledger_dir)
    meetings = item_meetings()
    summary = summarize(lines, meetings)
    payload = {
        "source": args.ref or args.ledger_dir.replace(str(ROOT) + "/", ""),
        "items": summary,
    }
    Path(args.out).write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    missing = sorted(set(meetings) - set(summary))
    print(f"Wrote {args.out}: {len(summary)} item(s); not in the ledger: {len(missing)}")
    if missing:
        print("  " + " ".join(missing))
    return 0


if __name__ == "__main__":
    sys.exit(main())
