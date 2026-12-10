#!/usr/bin/env python3
"""Quote each item's action and vote tally from the City Clerk's minutes.

For every meeting in the date window whose content/meetings/<date>.md has a
minutes_pdf, this downloads the minutes, finds each agenda item, and stores
on content/items/<file>.md, as quotes:

    minutes_action   every "Action:" paragraph, word for word
    minutes_tally    the printed tally, e.g. "11-0-0" or "8-2-0-1"
    minutes_noes / minutes_absent / minutes_recused / minutes_abstain
    minutes_page     the printed page where the action starts
    minutes_motion / minutes_second / minutes_motion_scope ("item" or "consent")
    minutes_status   clerk_draft or approved (from Legistar's minutes status)
    minutes_votes    per-member votes, only when the tally names everyone

With --votes it also adds money items (a dollar amount in the memo's
recommendation or fiscal quote) to data/votes.csv. An existing row is never
overwritten; a difference is printed for a person to check.

    python3 -m pip install pypdf
    python3 scripts/extract_minutes.py --since 2026-11-17 --until 2026-12-01 --votes
    python3 build.py

Offline, with a PDF already on disk:

    python3 scripts/extract_minutes.py --meeting 2026-11-17 --pdf minutes.pdf
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import tempfile
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))

from extract_memos import download  # noqa: E402
from minutes_extract import MEMBER_SLUGS, extract, outcome_word, read_pages  # noqa: E402
from record_lib import dump_record, load_record  # noqa: E402
from select_brief import has_dollar  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PACIFIC = ZoneInfo("America/Los_Angeles")

FIELD_GROUPS = (("noes", "minutes_noes"), ("absent", "minutes_absent"),
                ("recused", "minutes_recused"), ("abstain", "minutes_abstain"))
MINUTES_FIELDS = ("minutes_action", "minutes_tally", "minutes_noes", "minutes_absent",
                  "minutes_recused", "minutes_abstain", "minutes_page", "minutes_motion",
                  "minutes_second", "minutes_motion_scope", "minutes_status", "minutes_votes")


def long_day(value: str) -> str:
    d = date.fromisoformat(value)
    return f"{d.strftime('%B')} {d.day}, {d.year}"


def agenda_items(meeting: str) -> list[tuple[str, str]]:
    path = ROOT / "data" / "raw" / "city-council" / meeting / "eventitems.json"
    if not path.exists():
        return []
    rows = json.loads(path.read_text(encoding="utf-8"))
    return [(str(r.get("EventItemAgendaNumber") or "").strip(), str(r.get("EventItemTitle") or ""))
            for r in rows if isinstance(r, dict)]


def minutes_status(meeting_record: dict) -> str:
    status = str(meeting_record.get("minutes_status") or "").strip().lower()
    return "approved" if status == "final" else "clerk_draft"


def fields_for(found: dict, status: str) -> dict:
    tally = found.get("tally") or {}
    groups = tally.get("groups") or {}
    fields = {
        "minutes_action": found.get("action_text", ""),
        "minutes_tally": tally.get("numbers", ""),
        "minutes_page": str(found.get("page") or ""),
        "minutes_motion": found.get("motion", ""),
        "minutes_second": found.get("second", ""),
        "minutes_motion_scope": found.get("scope", ""),
        "minutes_status": status,
        "minutes_votes": found.get("votes") or {},
    }
    for key, field in FIELD_GROUPS:
        fields[field] = ", ".join(groups.get(key, []))
    return fields


def apply_meeting(meeting: str, pdf: Path, today: str) -> list[dict]:
    meeting_path = ROOT / "content" / "meetings" / f"{meeting}.md"
    meeting_record = load_record(meeting_path.read_text(encoding="utf-8"))
    pages = read_pages(pdf)
    status = minutes_status(meeting_record)
    results = extract(pages, agenda_items(meeting))
    changed: list[dict] = []
    for path in sorted((ROOT / "content" / "items").glob("*.md")):
        record = load_record(path.read_text(encoding="utf-8"))
        if record.get("meeting") != meeting:
            continue
        found = results.get(str(record.get("agenda_number") or "").strip())
        if not found or not found.get("actions"):
            continue
        new = fields_for(found, status)
        old = {k: record.get(k, "" if k != "minutes_votes" else {}) for k in MINUTES_FIELDS}
        if old == new:
            continue
        first_time = not record.get("minutes_action")
        record.update(new)
        kind = "draft minutes" if status == "clerk_draft" else "minutes"
        page = f", page {new['minutes_page']}" if new["minutes_page"] else ""
        if first_time:
            sentence = (f"Added the action and vote tally from the City Clerk’s {kind} for "
                        f"{long_day(meeting)}, quoted{page}.")
        else:
            sentence = (f"Updated the action and vote tally to match the City Clerk’s {kind} for "
                        f"{long_day(meeting)}{page}.")
        prior = str(record.get("update_note") or "").strip()
        record["update"] = today
        record["update_note"] = f"{prior} {sentence}".strip() if prior else sentence
        path.write_text(dump_record(record), encoding="utf-8")
        record["_path"] = path
        changed.append(record)
    return changed


def update_votes(records: list[dict], meetings: dict[str, dict]) -> list[str]:
    path = ROOT / "data" / "votes.csv"
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)
    index = {(r["meeting_date"], r["item_number"]): r for r in rows}
    notes: list[str] = []
    for rec in records:
        votes = rec.get("minutes_votes") or {}
        money = "\n".join([str(rec.get("recommendation") or ""), str(rec.get("fiscal") or "")])
        if not votes or not has_dollar(money):
            continue
        key = (rec["meeting"], str(rec.get("agenda_number")))
        row = {
            "meeting_date": key[0],
            "item_number": key[1],
            "item_title": str(rec.get("title") or ""),
            "money_amount": "",
            "outcome": outcome_word(str(rec.get("minutes_action") or "")),
            **{slug: votes.get(slug, "") for slug in MEMBER_SLUGS},
            "minutes_status": rec.get("minutes_status", "clerk_draft"),
            "minutes_url": str(meetings[key[0]].get("minutes_pdf") or ""),
            "brief_url": "",
        }
        old = index.get(key)
        if old is None:
            rows.append(row)
            index[key] = row
            notes.append(f"votes.csv: added {key[0]} item {key[1]}")
            continue
        differs = [s for s in MEMBER_SLUGS if (old.get(s) or "") != row[s]]
        if differs:
            notes.append(f"votes.csv: {key[0]} item {key[1]} differs for {', '.join(differs)}; left as is")
        elif old.get("minutes_status") != row["minutes_status"]:
            old["minutes_status"] = row["minutes_status"]
            notes.append(f"votes.csv: {key[0]} item {key[1]} minutes_status -> {row['minutes_status']}")
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r.get(k, "") for k in fieldnames})
    return notes


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--since", help="First meeting date, YYYY-MM-DD")
    p.add_argument("--until", help="Last meeting date, YYYY-MM-DD")
    p.add_argument("--meeting", help="One meeting date, with --pdf")
    p.add_argument("--pdf", type=Path, help="Minutes PDF already on disk")
    p.add_argument("--votes", action="store_true", help="Also add money items to data/votes.csv")
    args = p.parse_args(argv)

    today = datetime.now(PACIFIC).date().isoformat()
    meetings: dict[str, dict] = {}
    for path in sorted((ROOT / "content" / "meetings").glob("*.md")):
        rec = load_record(path.read_text(encoding="utf-8"))
        day = str(rec.get("date") or path.stem)
        if args.meeting and day != args.meeting:
            continue
        if args.since and day < args.since or args.until and day > args.until:
            continue
        if rec.get("minutes_pdf") or args.pdf:
            meetings[day] = rec
    if not meetings:
        print("No meetings with minutes in that window.")
        return 0

    changed: list[dict] = []
    for day, rec in meetings.items():
        if args.pdf:
            got = apply_meeting(day, args.pdf, today)
        else:
            with tempfile.TemporaryDirectory() as tmp:
                pdf = Path(tmp) / "minutes.pdf"
                download(str(rec["minutes_pdf"]), pdf)
                got = apply_meeting(day, pdf, today)
        changed.extend(got)
        for r in got:
            tally = r.get("minutes_tally") or "no tally"
            print(f"{day} {r.get('agenda_number')} {r.get('file')}: {tally}"
                  f"{'' if r.get('minutes_votes') else ' (no per-member votes)'}")
        print(f"{day}: {len(got)} item(s) updated")
    if args.votes:
        for note in update_votes(changed, meetings):
            print(note)
    print("Next: python3 build.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
