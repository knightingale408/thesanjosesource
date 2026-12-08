#!/usr/bin/env python3
"""Generate an RFC 5545 Civic Deadlines iCalendar feed (calendar.ics).

Builds a subscribe-once calendar for San José residents directly from data
already in the repo:
- Every City Council meeting in `content/meetings/*.md` (1:30–5:00 p.m. Pacific)
- The written public-comment deadline for each meeting (5:00 p.m. Pacific the
  day before, emailing city.clerk@sanjoseca.gov with the item number)
- Key fiscal milestones from `data/budget-documents.csv` (e.g. Budget Night)

Deterministic UIDs ensure calendar apps update events in place rather than
duplicating them on re-sync.

Usage:
    python3 scripts/build_calendar.py                     # preview summary
    python3 scripts/build_calendar.py --out calendar.ics  # write RFC 5545 .ics
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

from record_lib import load_record, parse_iso_date  # noqa: E402

SITE = "https://thesanjosesource.com"
ZOOM_URL = "https://sanjoseca.zoom.us/j/98221474336"
CLERK_EMAIL = "city.clerk@sanjoseca.gov"
CITY_HALL = "San José City Hall Council Chambers, 200 E. Santa Clara St., San José, CA 95113"

VTIMEZONE_LA = (
    "BEGIN:VTIMEZONE\r\n"
    "TZID:America/Los_Angeles\r\n"
    "BEGIN:STANDARD\r\n"
    "DTSTART:19701101T020000\r\n"
    "RRULE:FREQ=YEARLY;BYMONTH=11;BYDAY=1SU\r\n"
    "TZOFFSETFROM:-0700\r\n"
    "TZOFFSETTO:-0800\r\n"
    "TZNAME:PST\r\n"
    "END:STANDARD\r\n"
    "BEGIN:DAYLIGHT\r\n"
    "DTSTART:19700308T020000\r\n"
    "RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=2SU\r\n"
    "TZOFFSETFROM:-0800\r\n"
    "TZOFFSETTO:-0700\r\n"
    "TZNAME:PDT\r\n"
    "END:DAYLIGHT\r\n"
    "END:VTIMEZONE\r\n"
)


def _ics_escape(text: str) -> str:
    return (
        (text or "")
        .replace("\\", "\\\\")
        .replace("\r\n", "\n")
        .replace("\r", "\n")
        .replace("\n", "\\n")
        .replace(",", "\\,")
        .replace(";", "\\;")
    )


def _fold_line(line: str) -> str:
    """Fold an iCalendar content line at 75 octets per RFC 5545 Section 3.1."""
    raw = line.encode("utf-8")
    if len(raw) <= 75:
        return line
    out: list[str] = []
    cur = ""
    cur_bytes = 0
    limit = 75
    for ch in line:
        ch_len = len(ch.encode("utf-8"))
        if cur_bytes + ch_len > limit:
            out.append(cur)
            cur = " " + ch
            cur_bytes = 1 + ch_len
            limit = 75
        else:
            cur += ch
            cur_bytes += ch_len
    if cur:
        out.append(cur)
    return "\r\n".join(out)


def _vevent(
    *,
    uid: str,
    dtstamp: str,
    dtstart: str,
    dtend: str,
    summary: str,
    description: str,
    url: str,
    location: str = "",
    all_day: bool = False,
) -> str:
    lines = [
        "BEGIN:VEVENT",
        f"UID:{uid}",
        f"DTSTAMP:{dtstamp}",
    ]
    if all_day:
        lines.append(f"DTSTART;VALUE=DATE:{dtstart}")
        lines.append(f"DTEND;VALUE=DATE:{dtend}")
    else:
        lines.append(f"DTSTART;TZID=America/Los_Angeles:{dtstart}")
        lines.append(f"DTEND;TZID=America/Los_Angeles:{dtend}")
    lines.append(f"SUMMARY:{_ics_escape(summary)}")
    lines.append(f"DESCRIPTION:{_ics_escape(description)}")
    if location:
        lines.append(f"LOCATION:{_ics_escape(location)}")
    if url:
        lines.append(f"URL:{url}")
    lines.append("END:VEVENT")
    return "\r\n".join(_fold_line(line) for line in lines) + "\r\n"


def collect_events(repo: Path) -> list[dict]:
    """Collect Council meetings, comment deadlines, and budget milestones from the repo."""
    events: list[dict] = []
    seen_meeting_dates: set[str] = set()

    meetings_dir = repo / "content" / "meetings"
    if meetings_dir.is_dir():
        for path in sorted(meetings_dir.glob("*.md")):
            rec = load_record(path.read_text(encoding="utf-8"))
            mdate_str = str(rec.get("date") or path.stem).strip()
            try:
                mdate = parse_iso_date(mdate_str)
            except ValueError:
                continue
            seen_meeting_dates.add(mdate_str)
            body = str(rec.get("body") or "City Council")
            state = str(rec.get("state") or "")
            item_count = len(rec.get("files") or [])
            page_url = f"{SITE}/meetings/{mdate_str}/"
            legistar_url = str(rec.get("legistar_url") or "")

            # 1. Written public-comment deadline (day before, 5:00 p.m. PT)
            deadline_day = mdate - timedelta(days=1)
            events.append(
                {
                    "uid": f"comment-deadline-{mdate_str}@thesanjosesource.com",
                    "all_day": False,
                    "dtstart": f"{deadline_day.strftime('%Y%m%d')}T170000",
                    "dtend": f"{deadline_day.strftime('%Y%m%d')}T171500",
                    "summary": f"San José City Council written comments due (for {mdate.strftime('%b %d')} meeting)",
                    "description": (
                        f"Written public comments for the {mdate.strftime('%B %d, %Y')} {body} meeting "
                        f"are due by 5:00 p.m. Pacific. Email {CLERK_EMAIL} with the agenda item number "
                        f"in the subject line.\n\nAgenda & item pages ({item_count} kept items): {page_url}"
                    ),
                    "url": page_url,
                    "location": CLERK_EMAIL,
                }
            )

            # 2. City Council meeting (1:30–5:00 p.m. PT)
            desc = (
                f"San José {body} regular meeting ({item_count} tracked file(s); status: {state}).\n"
                f"Record page: {page_url}\n"
                f"Zoom: {ZOOM_URL}"
            )
            if legistar_url:
                desc += f"\nOfficial Legistar page: {legistar_url}"
            events.append(
                {
                    "uid": f"council-meeting-{mdate_str}@thesanjosesource.com",
                    "all_day": False,
                    "dtstart": f"{mdate.strftime('%Y%m%d')}T133000",
                    "dtend": f"{mdate.strftime('%Y%m%d')}T170000",
                    "summary": f"San José {body} Meeting",
                    "description": desc,
                    "url": page_url,
                    "location": CITY_HALL,
                }
            )

    # 3. Exact-date fiscal milestones from data/budget-documents.csv (e.g. Budget Night 2027-06-15)
    budget_csv = repo / "data" / "budget-documents.csv"
    if budget_csv.is_file():
        seen_budget_dates: set[str] = set()
        with budget_csv.open(encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                rel = (row.get("expected_release") or "").strip()
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", rel):
                    continue
                if "Budget Night" not in (row.get("notes") or ""):
                    continue
                if rel in seen_budget_dates:
                    continue
                seen_budget_dates.add(rel)
                bdate = date.fromisoformat(rel)
                next_day = bdate + timedelta(days=1)
                events.append(
                    {
                        "uid": f"budget-night-{rel}@thesanjosesource.com",
                        "all_day": True,
                        "dtstart": bdate.strftime("%Y%m%d"),
                        "dtend": next_day.strftime("%Y%m%d"),
                        "summary": f"San José Budget Night ({row.get('fiscal_year', '').strip()} Adopted Budget)",
                        "description": (
                            f"Scheduled adoption of San José's {row.get('fiscal_year', '').strip()} "
                            f"Operating and Capital Budgets.\nTrack City money decisions: {SITE}/"
                        ),
                        "url": f"{SITE}/budget-basics/",
                        "location": CITY_HALL,
                    }
                )

    events.sort(key=lambda e: (e["dtstart"], e["uid"]))
    return events


def render_ics(repo: Path, *, dtstamp: str | None = None) -> tuple[str, int]:
    """Render full RFC 5545 iCalendar text and return (ics_text, event_count)."""
    stamp = dtstamp or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    events = collect_events(repo)
    header_lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//The San Jose Source//Civic Deadlines//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:The San Jose Source — Civic Deadlines",
        "X-WR-TIMEZONE:America/Los_Angeles",
        "X-WR-CALDESC:San Jose City Council meetings, written public-comment deadlines, and budget milestones.",
    ]
    header = "\r\n".join(_fold_line(line) for line in header_lines) + "\r\n"
    body = "".join(
        _vevent(
            uid=e["uid"],
            dtstamp=stamp,
            dtstart=e["dtstart"],
            dtend=e["dtend"],
            summary=e["summary"],
            description=e["description"],
            url=e["url"],
            location=e["location"],
            all_day=e["all_day"],
        )
        for e in events
    )
    return header + VTIMEZONE_LA + body + "END:VCALENDAR\r\n", len(events)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", nargs="?", type=Path, default=ROOT)
    parser.add_argument("--out", type=Path, default=None, help="Write .ics output here (e.g. calendar.ics).")
    args = parser.parse_args(argv)

    ics_text, count = render_ics(args.repo)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_bytes(ics_text.encode("utf-8"))
        print(f"Wrote {args.out} ({count} event(s)).")
    else:
        print(f"Civic Deadlines feed ready: {count} event(s). Pass --out calendar.ics to write.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
