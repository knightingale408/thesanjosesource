#!/usr/bin/env python3
"""Step 7: check for posted City Clerk minutes and update the same record URLs.

Per docs/RECORD-SITE.md:
- After a meeting, check for a minutes file, an action name, or vote rows.
- San José's Legistar Web API often leaves EventMinutesFile, EventItemActionName,
  and vote rows empty even after the Clerk posts a draft minutes PDF on
  MeetingDetail.aspx. This script checks both the stored record / Legistar
  website page for a `View.ashx?M=M&ID=...&GUID=...` minutes link and parses
  item outcomes from the minutes PDF text.
- If no minutes exist yet, leave the state alone.
- When minutes exist, update the same `/meetings/<date>/` and `/items/<file>/`
  source files in place (never publish a new recap post), quoting the previous
  state and flagging draft vs. final minutes.

Usage:
  python3 scripts/update_minutes.py --meeting 2026-12-01
  python3 scripts/update_minutes.py --meeting 2026-12-01 --apply
  python3 scripts/update_minutes.py --meeting 2026-12-01 --minutes-pdf path/to/minutes.pdf --minutes-url "https://sanjose.legistar.com/View.ashx?M=M&ID=...&GUID=..." --apply
"""

from __future__ import annotations

import argparse
import html as html_lib
import re
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))

from memo_extract import pdf_to_text  # noqa: E402
from record_lib import (  # noqa: E402
    STATE_RECORDED,
    clean_text,
    dump_record,
    load_record,
    long_date,
    parse_iso_date,
)

ROOT = Path(__file__).resolve().parent.parent
SITE_BASE = "https://sanjose.legistar.com"
USER_AGENT = "TheSanJoseSource/1.0 (+https://thesanjosesource.com)"
PACIFIC = ZoneInfo("America/Los_Angeles")

MINUTES_LINK_RE = re.compile(
    r'href="(View\.ashx\?M=M&(?:amp;)?ID=\d+&(?:amp;)?GUID=[0-9A-Fa-f-]{36}(?:&(?:amp;)?G=[0-9A-Fa-f-]{36})?)"',
    re.IGNORECASE,
)
MINUTES_URL_VALID_RE = re.compile(
    r"^https://sanjose\.legistar\.com/View\.ashx\?M=M&ID=\d+&GUID=[0-9A-Fa-f-]{36}(?:&G=[0-9A-Fa-f-]{36})?$",
    re.IGNORECASE,
)
TALLY_RE = re.compile(r"\((\d{1,2}-\d{1,2}(?:-\d{1,2})?)(?:[.;,\s]*([^)]*))?\)")
ABSENT_RE = re.compile(r"Absent\s*:\s*([^.;)]+)", re.IGNORECASE)
MOTION_RE = re.compile(
    r"Upon motion by\s+([^,;]+?),\s+seconded by\s+([^,;]+?)(?:\s+and\s+|\s*,)",
    re.IGNORECASE,
)
ENACTMENT_RE = re.compile(
    r"\b(?:Ordinance\s+No\.?\s+[A-Z0-9-]+|Resolution\s+No\.?\s+[A-Z0-9-]+)",
    re.IGNORECASE,
)
ACTION_LINE_RE = re.compile(r"Action\s*:\s*(.+?)(?=\n\s*\n|\n\s*\d+\.\d+\s|\Z)", re.IGNORECASE | re.DOTALL)


def parse_minutes_url(html_text: str) -> str:
    """Return the first valid website View.ashx?M=M&ID=...&GUID=... minutes URL, or ''."""
    for raw in MINUTES_LINK_RE.findall(html_text or ""):
        href = html_lib.unescape(raw).strip()
        full = urllib.parse.urljoin(SITE_BASE + "/", href)
        if MINUTES_URL_VALID_RE.match(full):
            return full
    return ""


def fetch_minutes_url(meeting_url: str) -> str:
    """Fetch MeetingDetail.aspx and extract the minutes View.ashx link if posted."""
    if not meeting_url:
        return ""
    req = urllib.request.Request(meeting_url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            body = resp.read().decode("utf-8", errors="replace")
    except (urllib.error.HTTPError, urllib.error.URLError, OSError) as exc:
        raise SystemExit(f"Could not fetch meeting page {meeting_url}: {exc}") from exc
    return parse_minutes_url(body)


def download_pdf(url: str, dest: Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            data = resp.read()
    except (urllib.error.HTTPError, urllib.error.URLError, OSError) as exc:
        raise SystemExit(f"Could not download minutes PDF {url}: {exc}") from exc
    if not data.startswith(b"%PDF"):
        raise SystemExit(f"URL did not return a PDF document: {url}")
    dest.write_bytes(data)


def is_draft_minutes(text: str) -> bool:
    head = "\n".join((text or "").splitlines()[:25]).lower()
    return "draft" in head or "not yet approved" in head or "unapproved" in head


def _parse_action_details(action_text: str) -> dict[str, object]:
    cleaned = clean_text(action_text)
    tally = ""
    absent = ""
    for m in TALLY_RE.finditer(cleaned):
        tally = m.group(1)
        tail = m.group(2) or ""
        abs_m = ABSENT_RE.search(tail)
        if abs_m:
            absent = clean_text(abs_m.group(1)).rstrip(".")
        break
    if not absent:
        abs_m = ABSENT_RE.search(cleaned)
        if abs_m:
            absent = clean_text(abs_m.group(1)).rstrip(".")
    mover = ""
    seconder = ""
    mot = MOTION_RE.search(cleaned)
    if mot:
        mover = clean_text(mot.group(1))
        seconder = clean_text(mot.group(2))
    enactments = list(dict.fromkeys(clean_text(e) for e in ENACTMENT_RE.findall(cleaned)))
    return {
        "action_sentence": cleaned,
        "tally": tally,
        "absent": absent,
        "mover": mover,
        "seconder": seconder,
        "enactments": enactments,
    }


def _find_consent_outcome(text: str) -> dict[str, object] | None:
    """Locate the Consent Calendar umbrella vote in San José City Clerk minutes."""
    m = re.search(
        r"CONSENT\s+CALENDAR\b.*?(Action\s*:\s*.*?)(?=\n\s*\n\s*(?:2\.\d+|3\.\d+|END\s+OF\s+CONSENT)|\Z)",
        text,
        re.IGNORECASE | re.DOTALL,
    )
    if not m:
        m = re.search(
            r"(Action\s*:\s*[^\n]*Consent\s+Calendar[^\n]*(?:\n(?![A-Z0-9]+\.\d+\s)[^\n]+)*)",
            text,
            re.IGNORECASE,
        )
    if not m:
        return None
    act = re.sub(r"^Action\s*:\s*", "", m.group(1), flags=re.IGNORECASE)
    details = _parse_action_details(act)
    details["consent"] = True
    return details


def _slice_item_blocks(text: str, agenda_numbers: list[str]) -> dict[str, str]:
    """Extract text slice for each agenda item number (e.g. 2.8, 6.1, 8.1)."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    positions: list[tuple[int, str]] = []
    wanted = {num.strip() for num in agenda_numbers if num and num.strip()}
    if not wanted:
        return {}
    heading_re = re.compile(r"(?m)^\s*(\d+\.\d+)\s+(?=\S)")
    for match in heading_re.finditer(normalized):
        num = match.group(1)
        if num in wanted:
            positions.append((match.start(), num))
    # Also mark any other item numbers as block terminators so slices don't bleed.
    all_headings = [m.start() for m in heading_re.finditer(normalized)]
    blocks: dict[str, str] = {}
    for start, num in positions:
        next_starts = [pos for pos in all_headings if pos > start]
        end = next_starts[0] if next_starts else len(normalized)
        chunk = normalized[start:end]
        # Keep the longest / most informative block if an item number appears twice (e.g. TOC + body).
        if num not in blocks or len(chunk) > len(blocks[num]):
            blocks[num] = chunk
    return blocks


def parse_minutes_outcomes(
    minutes_text: str,
    agenda_numbers: list[str],
    *,
    sections_by_agenda: dict[str, str] | None = None,
) -> dict[str, dict[str, object]]:
    """Parse per-item outcomes from San José City Clerk minutes text.

    Only returns facts explicitly printed in the minutes. Never invents votes.
    """
    sections_by_agenda = sections_by_agenda or {}
    consent = _find_consent_outcome(minutes_text)
    blocks = _slice_item_blocks(minutes_text, agenda_numbers)
    outcomes: dict[str, dict[str, object]] = {}

    for num in agenda_numbers:
        if not num:
            continue
        block = blocks.get(num, "")
        act_match = ACTION_LINE_RE.search(block) if block else None
        enactments_in_block = list(
            dict.fromkeys(clean_text(e) for e in ENACTMENT_RE.findall(block))
        ) if block else []

        if act_match:
            details = _parse_action_details(act_match.group(1))
            if enactments_in_block and not details["enactments"]:
                details["enactments"] = enactments_in_block
            details["consent"] = False
            outcomes[num] = details
            continue

        sec = (sections_by_agenda.get(num) or "").lower()
        is_consent_item = "consent" in sec or num.startswith("2.")
        if consent and is_consent_item:
            inherited = dict(consent)
            inherited["enactments"] = enactments_in_block
            outcomes[num] = inherited

    return outcomes


def format_item_update_note(
    *,
    meeting_date: str,
    update_date: str,
    prior_state: str,
    draft: bool,
    agenda_number: str,
    outcome: dict[str, object] | None,
) -> str:
    """Compose a strictly factual, neutrality-lint-safe update_note sentence block."""
    when_label = long_date(parse_iso_date(update_date))
    meeting_label = long_date(parse_iso_date(meeting_date))
    kind_phrase = "draft minutes" if draft else "minutes"
    parts = [
        f'{when_label}: the state was "{prior_state}." '
        f"The City Clerk’s {meeting_label} {kind_phrase} record the action."
    ]
    if draft:
        parts.append("Those minutes are not finalized.")

    if outcome:
        tally = str(outcome.get("tally") or "")
        absent = str(outcome.get("absent") or "")
        mover = str(outcome.get("mover") or "")
        seconder = str(outcome.get("seconder") or "")
        enactments = [str(e) for e in (outcome.get("enactments") or []) if e]
        consent = bool(outcome.get("consent"))
        action_sentence = str(outcome.get("action_sentence") or "")

        if consent:
            vote_desc = f"Approved on the {meeting_label} consent calendar"
            if tally:
                vote_desc += f", {tally}"
            if absent:
                vote_desc += f" (Absent: {absent})"
            parts.append(vote_desc + ".")
            if mover and seconder:
                parts.append(f"The consent motion was by {mover}, seconded by {seconder}.")
        elif action_sentence:
            parts.append(f"Minutes action: {action_sentence}")
        if enactments:
            label = ", ".join(enactments)
            suffix = f" (item {agenda_number})" if agenda_number else ""
            parts.append(f"Recorded enactment: {label}{suffix}.")
        elif agenda_number and consent:
            parts.append(f"Agenda item {agenda_number}.")

    parts.append(
        f"The {kind_phrase} are linked under Official links. "
        "Legistar’s data feed still shows no action name and no vote rows."
    )
    return " ".join(parts)


def format_meeting_update_note(
    *,
    meeting_date: str,
    update_date: str,
    prior_state: str,
    draft: bool,
) -> str:
    when_label = long_date(parse_iso_date(update_date))
    meeting_label = long_date(parse_iso_date(meeting_date))
    kind_phrase = "draft minutes" if draft else "minutes"
    parts = [
        f'{when_label}: the state was "{prior_state}." '
        f"The City Clerk posted {kind_phrase} for {meeting_label}."
    ]
    if draft:
        parts.append("Those minutes are not finalized.")
    parts.append(
        "The state is now Recorded, and the minutes are linked below. "
        "Legistar’s data feed still has no minutes file, no action names, and no vote rows."
    )
    return " ".join(parts)


def _write_lf(path: Path, text: str) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def apply_minutes_update(
    root: Path,
    meeting_date: str,
    *,
    minutes_url: str,
    minutes_text: str,
    update_date: str,
    as_of_stamp: str,
    draft: bool | None = None,
    apply: bool = False,
) -> dict[str, object]:
    """Update the existing meeting and item files in place when minutes exist.

    If `minutes_url` is empty, leaves every file and state completely unchanged.
    """
    meeting_path = root / "content" / "meetings" / f"{meeting_date}.md"
    if not meeting_path.is_file():
        raise FileNotFoundError(f"Meeting record not found: {meeting_path}")

    meeting_rec = load_record(meeting_path.read_text(encoding="utf-8"))
    if not minutes_url:
        return {
            "meeting": meeting_date,
            "changed": False,
            "reason": "no minutes URL found; state left unchanged",
            "items_updated": 0,
        }

    is_draft = is_draft_minutes(minutes_text) if draft is None else draft
    file_numbers = [str(f) for f in (meeting_rec.get("files") or [])]

    item_records: list[tuple[Path, dict]] = []
    agenda_numbers: list[str] = []
    sections_by_agenda: dict[str, str] = {}
    for file_no in file_numbers:
        p = root / "content" / "items" / f"{file_no}.md"
        if not p.is_file():
            continue
        rec = load_record(p.read_text(encoding="utf-8"))
        item_records.append((p, rec))
        ag = str(rec.get("agenda_number") or "").strip()
        if ag:
            agenda_numbers.append(ag)
            sections_by_agenda[ag] = str(rec.get("section") or "")

    outcomes = parse_minutes_outcomes(
        minutes_text,
        agenda_numbers,
        sections_by_agenda=sections_by_agenda,
    )

    prior_meeting_state = str(meeting_rec.get("state") or "")
    meeting_changed = (
        prior_meeting_state != STATE_RECORDED
        or str(meeting_rec.get("minutes_pdf") or "") != minutes_url
    )
    if meeting_changed:
        meeting_rec["state"] = STATE_RECORDED
        meeting_rec["minutes_pdf"] = minutes_url
        meeting_rec["minutes_status"] = "Draft" if is_draft else "Final"
        meeting_rec["as_of"] = as_of_stamp
        meeting_rec["update"] = update_date
        note = format_meeting_update_note(
            meeting_date=meeting_date,
            update_date=update_date,
            prior_state=prior_meeting_state or "Outcome not posted",
            draft=is_draft,
        )
        old_note = str(meeting_rec.get("update_note") or "").strip()
        meeting_rec["update_note"] = f"{old_note} {note}".strip() if old_note else note
        if apply:
            _write_lf(meeting_path, dump_record(meeting_rec))

    updated_items = 0
    matched_outcomes = 0
    for item_path, rec in item_records:
        ag = str(rec.get("agenda_number") or "").strip()
        outcome = outcomes.get(ag)
        if outcome:
            matched_outcomes += 1
        prior_state = str(rec.get("state") or "")
        item_changed = (
            prior_state != STATE_RECORDED
            or str(rec.get("minutes_pdf") or "") != minutes_url
        )
        if not item_changed:
            continue
        rec["state"] = STATE_RECORDED
        rec["minutes_pdf"] = minutes_url
        rec["as_of"] = as_of_stamp
        rec["update"] = update_date
        note = format_item_update_note(
            meeting_date=meeting_date,
            update_date=update_date,
            prior_state=prior_state or "Outcome not posted",
            draft=is_draft,
            agenda_number=ag,
            outcome=outcome,
        )
        old_note = str(rec.get("update_note") or "").strip()
        rec["update_note"] = f"{old_note} {note}".strip() if old_note else note
        if apply:
            _write_lf(item_path, dump_record(rec))
        updated_items += 1

    return {
        "meeting": meeting_date,
        "changed": meeting_changed or updated_items > 0,
        "draft": is_draft,
        "minutes_url": minutes_url,
        "items_total": len(item_records),
        "items_updated": updated_items,
        "outcomes_parsed": matched_outcomes,
        "applied": apply,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--meeting", required=True, help="Meeting date YYYY-MM-DD (must exist in content/meetings/).")
    parser.add_argument("--minutes-url", default="", help="Override minutes View.ashx URL instead of fetching MeetingDetail.aspx.")
    parser.add_argument("--minutes-pdf", type=Path, default=None, help="Local minutes PDF path (skips downloading minutes URL).")
    parser.add_argument("--minutes-text", type=Path, default=None, help="Local plain-text minutes file (skips PDF extraction).")
    parser.add_argument("--apply", action="store_true", help="Write changes to content/meetings/ and content/items/. Default is dry-run.")
    args = parser.parse_args(argv)

    meeting_path = ROOT / "content" / "meetings" / f"{args.meeting}.md"
    if not meeting_path.is_file():
        raise SystemExit(f"Meeting file not found: {meeting_path}")
    meeting_rec = load_record(meeting_path.read_text(encoding="utf-8"))

    minutes_url = args.minutes_url.strip() or str(meeting_rec.get("minutes_pdf") or "").strip()
    if not minutes_url:
        legistar_url = str(meeting_rec.get("legistar_url") or "").strip()
        minutes_url = fetch_minutes_url(legistar_url)

    if not minutes_url:
        print(f"Meeting {args.meeting}: no minutes posted yet. Leaving state unchanged ({meeting_rec.get('state')}).")
        return 0

    if not MINUTES_URL_VALID_RE.match(minutes_url):
        raise SystemExit(f"Refusing non-GUID minutes URL: {minutes_url}")

    if args.minutes_text:
        minutes_text = args.minutes_text.read_text(encoding="utf-8")
    elif args.minutes_pdf:
        minutes_text = pdf_to_text(args.minutes_pdf)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            pdf_path = Path(tmp) / "minutes.pdf"
            download_pdf(minutes_url, pdf_path)
            minutes_text = pdf_to_text(pdf_path)

    now = datetime.now(PACIFIC).replace(microsecond=0)
    summary = apply_minutes_update(
        ROOT,
        args.meeting,
        minutes_url=minutes_url,
        minutes_text=minutes_text,
        update_date=now.date().isoformat(),
        as_of_stamp=now.isoformat(),
        apply=args.apply,
    )
    mode = "APPLIED" if args.apply else "DRY RUN (pass --apply to write)"
    print(f"[{mode}] Meeting {summary['meeting']}:")
    print(f"  Minutes URL: {summary.get('minutes_url')}")
    print(f"  Draft minutes: {summary.get('draft')}")
    print(f"  Items matched in minutes: {summary.get('outcomes_parsed')} / {summary.get('items_total')}")
    print(f"  Items to update: {summary.get('items_updated')}")
    if args.apply and summary.get("changed"):
        print("Next: python3 build.py && python3 scripts/lint_record_pages.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
