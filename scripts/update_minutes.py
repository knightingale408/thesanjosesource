#!/usr/bin/env python3
"""Step 7 (consolidated): Clerk minutes parser, in-place record updater, and vote database.

Single entry point combining:
- Website `MeetingDetail.aspx` minutes-link detection (`View.ashx?M=M&ID=...&GUID=...`)
  and local PDF / plain-text offline operation (`--minutes-pdf`, `--minutes-text`).
- Title-checked item matching from City Clerk minutes PDFs so misreads or wrong PDFs
  match nothing (`extract()`).
- Strict 11-seat tally validation (`parse_tally()`) and per-councilmember roll calls
  (`member_votes()`, `mahan` through `foley`) derived only when every non-yes member
  is explicitly named and valid.
- Structured `minutes_*` item front-matter fields rendered by `render_records.py`
  plus factual `update_note` entries on `/meetings/<date>/` and `/items/<file>/`.
- Non-destructive `data/votes.csv` updates (`--votes`) — existing rows are never
  overwritten; differences are flagged for human review.
- Human spot-check sheet generation at `research/vote-checks/<date>.md` listing each
  derived row, tally, and PDF page so Jay can verify 2–3 rows in ~5 minutes.

Usage:
  python3 scripts/update_minutes.py --meeting 2026-12-01 --minutes-pdf minutes.pdf --minutes-url "https://sanjose.legistar.com/View.ashx?M=M&ID=...&GUID=..." --apply --votes
  python3 scripts/update_minutes.py --meeting 2026-12-01 --apply --votes
"""

from __future__ import annotations

import argparse
import csv
import html as html_lib
import json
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
from select_brief import has_dollar  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SITE_BASE = "https://sanjose.legistar.com"
USER_AGENT = "TheSanJoseSource/1.0 (+https://thesanjosesource.com)"
PACIFIC = ZoneInfo("America/Los_Angeles")

SEATS = 11

# Same order as the columns of data/votes.csv.
MEMBER_SLUGS = (
    "mahan",
    "kamei",
    "campos",
    "tordillos",
    "cohen",
    "ortiz",
    "mulcahy",
    "doan",
    "candelas",
    "casey",
    "foley",
)

FIELD_GROUPS = (
    ("noes", "minutes_noes"),
    ("absent", "minutes_absent"),
    ("recused", "minutes_recused"),
    ("abstain", "minutes_abstain"),
)
MINUTES_FIELDS = (
    "minutes_action",
    "minutes_tally",
    "minutes_noes",
    "minutes_absent",
    "minutes_recused",
    "minutes_abstain",
    "minutes_page",
    "minutes_motion",
    "minutes_second",
    "minutes_motion_scope",
    "minutes_status",
    "minutes_votes",
)

MINUTES_LINK_RE = re.compile(
    r'href="(View\.ashx\?M=M&(?:amp;)?ID=\d+&(?:amp;)?GUID=[0-9A-Fa-f-]{36}(?:&(?:amp;)?G=[0-9A-Fa-f-]{36})?)"',
    re.IGNORECASE,
)
MINUTES_URL_VALID_RE = re.compile(
    r"^https://sanjose\.legistar\.com/View\.ashx\?M=M&ID=\d+&GUID=[0-9A-Fa-f-]{36}(?:&G=[0-9A-Fa-f-]{36})?$",
    re.IGNORECASE,
)

# Page-aware Clerk minutes parsing patterns (from minutes_extract)
PAGE_MARK = re.compile(r"\[Page (\d+)\]")
CLOSED_SESSION_PAGE = re.compile(r"CITY COUNCIL CLOSED SESSION AGENDA", re.IGNORECASE)
RUNNING_HEADER = re.compile(
    r"^\s*San José City Council\s+[A-Z][a-z]+ \d{1,2}, \d{4}\s*$|^\s*\[Page \d+\]\s*$"
)
AGENDA_NUMBER = re.compile(r"^\d{1,2}\.\d{1,2}$")
SECTION_HEADER = re.compile(
    r"^\s*(?:\d{1,2}\.\s+[A-Z][A-Z ,&/\-’']{3,}|END OF CONSENT CALENDAR|•\s*Adjournment|•\s*Open Forum)\s*$"
)
TALLY = re.compile(
    r"\((\d{1,2})-(\d{1,2})-(\d{1,2})(?:-(\d{1,2}))?((?:\s*;\s*[A-Za-z]+\s*:\s*[^;)]+)*)\s*\)"
)
NAME_GROUP = re.compile(r"([A-Za-z]+)\s*:\s*([^;]+)")
MOTION = re.compile(
    r"Upon motion by ((?:Councilmember|Vice Mayor|Mayor)\s+[^,]+?),\s*seconded by\s+"
    r"((?:Councilmember|Vice Mayor|Mayor)\s+[^,]+?),",
    re.DOTALL,
)
CONSENT_ACTION = re.compile(r"the Consent Calendar was approved as a whole", re.IGNORECASE)

GROUP_KEYS = {
    "noes": "noes",
    "no": "noes",
    "absent": "absent",
    "recused": "recused",
    "recusal": "recused",
    "abstain": "abstain",
    "abstained": "abstain",
    "abstentions": "abstain",
}
GROUP_VOTE = {"noes": "no", "absent": "absent", "recused": "recused", "abstain": "abstain"}

OUTCOME_WORDS = (
    "denied",
    "continued",
    "deferred",
    "dropped",
    "referred",
    "passed for publication",
    "adopted",
    "approved",
    "accepted",
)

# Plain-text fallback regexes (for legacy/plain-text inputs without [Page N] markers)
TALLY_RE = re.compile(r"\((\d{1,2}-\d{1,2}(?:-\d{1,2})?)(?:[.;,\s]*([^)]*))?\)")
ABSENT_RE = re.compile(r"Absent\s*:\s*([^.;)]+)", re.IGNORECASE)
MOTION_RE = re.compile(
    r"Upon motion by\s+([^,;]+?),\s*seconded by\s+([^,;]+?)(?:\s+and\s+|\s*,)",
    re.IGNORECASE,
)
ENACTMENT_RE = re.compile(
    r"\b(?:Ordinance\s+No\.?\s+[A-Z0-9-]+|Resolution\s+No\.?\s+[A-Z0-9-]+)",
    re.IGNORECASE,
)
ACTION_LINE_RE = re.compile(
    r"Action\s*:\s*(.+?)(?=\n\s*\n|\n\s*\d+\.\d+\s|\Z)",
    re.IGNORECASE | re.DOTALL,
)


# ---------------------------------------------------------------- URL & PDF I/O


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


def read_pages(path: Path) -> list[tuple[str, str]]:
    """Return (printed page number, text) for each PDF page before closed session."""
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise SystemExit(
            "Minutes need pypdf. Install it with: python3 -m pip install pypdf"
        ) from exc
    pages: list[tuple[str, str]] = []
    for page in PdfReader(str(path)).pages:
        text = page.extract_text() or ""
        if CLOSED_SESSION_PAGE.search(text):
            break
        mark = PAGE_MARK.search(text)
        pages.append((mark.group(1) if mark else "", text))
    return pages


# ---------------------------------------------------------------- Title-checked minutes parser


def is_draft(pages: list[tuple[str, str]]) -> bool:
    first = pages[0][1] if pages else ""
    return bool(re.search(r"\bDraft Minutes\b", first, re.IGNORECASE))


def is_draft_minutes(text: str) -> bool:
    head = "\n".join((text or "").splitlines()[:25]).lower()
    return "draft" in head or "not yet approved" in head or "unapproved" in head


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def _lines(pages: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Every line with its printed page, running headers dropped."""
    out: list[tuple[str, str]] = []
    for printed, text in pages:
        for line in text.split("\n"):
            if RUNNING_HEADER.match(line):
                continue
            out.append((printed, line.rstrip()))
    return out


def _clean(lines: list[str]) -> str:
    text = " ".join(part.strip() for part in lines if part.strip())
    return re.sub(r"\s+", " ", text).strip()


def parse_tally(raw: str) -> dict:
    """Split a printed tally into counts and named groups, and validate 11 seats."""
    match = TALLY.search(raw or "")
    if not match:
        return {}
    yes, no, absent = (int(match.group(i)) for i in (1, 2, 3))
    fourth = int(match.group(4)) if match.group(4) else 0
    groups: dict[str, list[str]] = {}
    for label, names in NAME_GROUP.findall(match.group(5) or ""):
        key = GROUP_KEYS.get(label.lower())
        if not key:
            continue
        groups.setdefault(key, []).extend(
            n.strip() for n in re.split(r",|\band\b", names) if n.strip()
        )
    numbers = f"{yes}-{no}-{absent}" + (f"-{match.group(4)}" if match.group(4) else "")
    named_other = len(groups.get("recused", [])) + len(groups.get("abstain", []))
    valid = (
        yes + no + absent + fourth == SEATS
        and (no == 0 or len(groups.get("noes", [])) == no)
        and (absent == 0 or len(groups.get("absent", [])) == absent)
        and (fourth == 0 or named_other == fourth)
    )
    return {
        "raw": match.group(0),
        "numbers": numbers,
        "yes": yes,
        "no": no,
        "absent": absent,
        "other": fourth,
        "groups": groups,
        "valid": valid,
    }


def member_votes(tally: dict) -> dict[str, str]:
    """Per-member votes, only when every non-yes member is named and valid."""
    if not tally or not tally.get("valid"):
        return {}
    votes = {slug: "yes" for slug in MEMBER_SLUGS}
    named = 0
    for key, names in tally.get("groups", {}).items():
        for name in names:
            slug = _norm(name.split()[-1])
            if slug not in votes or votes[slug] != "yes":
                return {}
            votes[slug] = GROUP_VOTE[key]
            named += 1
    if named != tally["no"] + tally["absent"] + tally["other"]:
        return {}
    return votes


def outcome_word(action_text: str) -> str:
    """The first outcome word the action itself uses, for data/votes.csv."""
    lowered = (action_text or "").lower()
    hits = [(lowered.find(w), w) for w in OUTCOME_WORDS if w in lowered]
    return min(hits)[1] if hits else ""


def _find_headers(lines: list[tuple[str, str]], items: list[tuple[str, str]]) -> dict[str, int]:
    """Title-checked heading match: prevents matching numbers cited inside another item."""
    found: dict[str, int] = {}
    for number, title in items:
        want = _norm(title)[:24]
        pattern = re.compile(rf"^\s*{re.escape(number)}\s+(\S.*)$")
        for i, (_, line) in enumerate(lines):
            match = pattern.match(line)
            if not match:
                continue
            following = match.group(1) + " " + (lines[i + 1][1] if i + 1 < len(lines) else "")
            got = _norm(following)
            if want and (got.startswith(want) or want.startswith(got[: len(want)])):
                found[number] = i
                break
    return found


def _actions(block: list[tuple[str, str]]) -> list[dict]:
    """Each 'Action:' paragraph in a block, up to and including its tally."""
    actions: list[dict] = []
    starts = [i for i, (_, line) in enumerate(block) if line.lstrip().startswith("Action:")]
    for n, start in enumerate(starts):
        stop = starts[n + 1] if n + 1 < len(starts) else len(block)
        collected: list[str] = []
        tally: dict = {}
        for _, line in block[start:stop]:
            collected.append(line)
            if TALLY.search(line):
                tally = parse_tally(line)
                break
        text = _clean(collected)
        if text.startswith("Action:"):
            text = text[len("Action:") :].strip()
        actions.append({"text": text, "page": block[start][0], "tally": tally})
    return actions


def _consent_motion(lines: list[tuple[str, str]], first_consent: int | None) -> dict:
    """The consent calendar's motion, applied to items adopted on consent."""
    if first_consent is None:
        return {}
    window = lines[max(0, first_consent - 40) : first_consent]
    text = _clean([line for _, line in window])
    if not CONSENT_ACTION.search(text):
        return {}
    match = MOTION.search(text)
    if not match:
        return {}
    excluded = re.findall(r"excluding Items? ([\d., and]+?)(?:,|;| which)", text)
    pulled = set(re.findall(r"\d{1,2}\.\d{1,2}", " ".join(excluded)))
    return {"motion": match.group(1).strip(), "second": match.group(2).strip(), "pulled": pulled}


def extract(pages: list[tuple[str, str]], items: list[tuple[str, str]]) -> dict[str, dict]:
    """Title-checked extraction mapping agenda number -> quoted minutes data."""
    items = [(n, t) for n, t in items if AGENDA_NUMBER.match(n or "")]
    lines = _lines(pages)
    headers = _find_headers(lines, items)
    order = sorted(headers.items(), key=lambda kv: kv[1])
    consent_starts = [i for n, i in order if n.startswith("2.")]
    consent = _consent_motion(lines, min(consent_starts) if consent_starts else None)

    results: dict[str, dict] = {}
    for pos, (number, start) in enumerate(order):
        end = order[pos + 1][1] if pos + 1 < len(order) else len(lines)
        for j in range(start + 1, end):
            if SECTION_HEADER.match(lines[j][1]):
                end = j
                break
        block = lines[start:end]
        actions = _actions(block)
        if not actions:
            results[number] = {"found": True, "actions": []}
            continue
        with_tally = [a for a in actions if a["tally"]]
        last = with_tally[-1] if with_tally else actions[-1]
        own = MOTION.search(" ".join(a["text"] for a in actions))
        if own:
            motion = {"motion": own.group(1).strip(), "second": own.group(2).strip(), "scope": "item"}
        elif number.startswith("2.") and consent and number not in consent.get("pulled", set()):
            motion = {"motion": consent["motion"], "second": consent["second"], "scope": "consent"}
        else:
            motion = {}
        results[number] = {
            "found": True,
            "actions": actions,
            "action_text": "\n\n".join(a["text"] for a in actions),
            "page": actions[0]["page"],
            "tally": last["tally"],
            "votes": member_votes(last["tally"]),
            **motion,
        }
    return results


def fields_for(found: dict, status: str) -> dict:
    """Convert an `extract()` item entry into item front-matter `minutes_*` fields."""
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
    for key, field_name in FIELD_GROUPS:
        fields[field_name] = ", ".join(groups.get(key, []))
    return fields


# ---------------------------------------------------------------- Plain-text fallback parser


def _parse_action_details(action_text: str) -> dict[str, object]:
    cleaned = clean_text(action_text)
    parsed_tally = parse_tally(cleaned)
    tally = parsed_tally.get("numbers", "") if parsed_tally else ""
    absent = ", ".join(parsed_tally.get("groups", {}).get("absent", [])) if parsed_tally else ""
    if not tally:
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
        "tally_parsed": parsed_tally,
        "votes": member_votes(parsed_tally) if parsed_tally else {},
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
    all_headings = [m.start() for m in heading_re.finditer(normalized)]
    blocks: dict[str, str] = {}
    for start, num in positions:
        next_starts = [pos for pos in all_headings if pos > start]
        end = next_starts[0] if next_starts else len(normalized)
        chunk = normalized[start:end]
        if num not in blocks or len(chunk) > len(blocks[num]):
            blocks[num] = chunk
    return blocks


def parse_minutes_outcomes(
    minutes_text: str,
    agenda_numbers: list[str],
    *,
    sections_by_agenda: dict[str, str] | None = None,
) -> dict[str, dict[str, object]]:
    """Parse per-item outcomes from plain-text minutes. Never invents votes."""
    sections_by_agenda = sections_by_agenda or {}
    consent = _find_consent_outcome(minutes_text)
    blocks = _slice_item_blocks(minutes_text, agenda_numbers)
    outcomes: dict[str, dict[str, object]] = {}

    for num in agenda_numbers:
        if not num:
            continue
        block = blocks.get(num, "")
        act_match = ACTION_LINE_RE.search(block) if block else None
        enactments_in_block = (
            list(dict.fromkeys(clean_text(e) for e in ENACTMENT_RE.findall(block)))
            if block
            else []
        )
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


# ---------------------------------------------------------------- Record notes, votes.csv & spot-check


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
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def update_votes_csv(
    root: Path,
    records: list[dict],
    *,
    minutes_url: str,
    apply: bool = False,
) -> tuple[list[str], list[dict]]:
    """Append verified money-item roll calls to data/votes.csv without overwriting existing rows.

    Returns (notes, derived_rows_for_spot_check).
    """
    path = root / "data" / "votes.csv"
    default_fields = [
        "meeting_date",
        "item_number",
        "item_title",
        "money_amount",
        "outcome",
        *MEMBER_SLUGS,
        "minutes_status",
        "minutes_url",
        "brief_url",
    ]
    if path.exists():
        with path.open(encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            fieldnames = list(reader.fieldnames or default_fields)
            rows = list(reader)
    else:
        fieldnames = default_fields
        rows = []

    index = {(r.get("meeting_date", ""), r.get("item_number", "")): r for r in rows}
    notes: list[str] = []
    spot_rows: list[dict] = []

    for rec in records:
        votes = rec.get("minutes_votes") or {}
        if not votes:
            continue
        money = "\n".join(
            [str(rec.get("recommendation") or ""), str(rec.get("fiscal") or ""), str(rec.get("title") or "")]
        )
        if not has_dollar(money):
            continue
        meeting_date = str(rec.get("meeting") or "")
        item_num = str(rec.get("agenda_number") or "")
        key = (meeting_date, item_num)
        row = {
            "meeting_date": meeting_date,
            "item_number": item_num,
            "item_title": str(rec.get("title") or ""),
            "money_amount": "",
            "outcome": outcome_word(str(rec.get("minutes_action") or "")),
            **{slug: votes.get(slug, "") for slug in MEMBER_SLUGS},
            "minutes_status": str(rec.get("minutes_status") or "clerk_draft"),
            "minutes_url": minutes_url or str(rec.get("minutes_pdf") or ""),
            "brief_url": "",
        }
        spot_rows.append(
            {
                "file": str(rec.get("file") or ""),
                "item_number": item_num,
                "item_title": row["item_title"],
                "tally": str(rec.get("minutes_tally") or ""),
                "page": str(rec.get("minutes_page") or ""),
                "outcome": row["outcome"],
                "minutes_status": row["minutes_status"],
                "non_yes": {s: v for s, v in votes.items() if v != "yes"},
            }
        )
        old = index.get(key)
        if old is None:
            rows.append(row)
            index[key] = row
            notes.append(f"votes.csv: added {meeting_date} item {item_num}")
            continue
        differs = [s for s in MEMBER_SLUGS if (old.get(s) or "") != row[s]]
        if differs:
            notes.append(
                f"votes.csv: {meeting_date} item {item_num} differs for {', '.join(differs)}; left as is"
            )
        elif old.get("minutes_status") != row["minutes_status"]:
            old["minutes_status"] = row["minutes_status"]
            notes.append(
                f"votes.csv: {meeting_date} item {item_num} minutes_status -> {row['minutes_status']}"
            )

    if apply and (notes or not path.exists()):
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, lineterminator="\n")
            writer.writeheader()
            for r in rows:
                writer.writerow({k: r.get(k, "") for k in fieldnames})
    return notes, spot_rows


def write_spot_check_report(
    root: Path,
    meeting_date: str,
    spot_rows: list[dict],
    *,
    minutes_url: str,
    draft: bool,
) -> Path:
    """Write a ~5-minute human spot-check list to research/vote-checks/<date>.md."""
    out_path = root / "research" / "vote-checks" / f"{meeting_date}.md"
    status_label = "City Clerk draft minutes" if draft else "Approved City Clerk minutes"
    lines = [
        f"# Vote Spot-Check — {meeting_date}",
        "",
        f"- **Source:** [{status_label}]({minutes_url})" if minutes_url else f"- **Source:** {status_label}",
        f"- **Derived money-item rows:** {len(spot_rows)}",
        "- **How to check (~5 min):** Open 2–3 rows below on the cited PDF page and confirm the tally and named non-yes members match the printed minutes.",
        "",
        "| Check | Item | File | Page | Tally | Outcome | Non-Yes Members | Title |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in spot_rows:
        non_yes = ", ".join(f"{k}: {v}" for k, v in sorted(r["non_yes"].items())) or "none (unanimous)"
        page = f"p. {r['page']}" if r["page"] else "—"
        title = r["item_title"].replace("|", "/")[:80]
        lines.append(
            f"| [ ] | {r['item_number']} | {r['file']} | {page} | {r['tally'] or '—'} | "
            f"{r['outcome'] or '—'} | {non_yes} | {title} |"
        )
    lines.append("")
    _write_lf(out_path, "\n".join(lines))
    return out_path


def _agenda_items_from_raw(root: Path, meeting_date: str, fallback_items: list[tuple[str, str]]) -> list[tuple[str, str]]:
    path = root / "data" / "raw" / "city-council" / meeting_date / "eventitems.json"
    if path.exists():
        rows = json.loads(path.read_text(encoding="utf-8"))
        out = [
            (str(r.get("EventItemAgendaNumber") or "").strip(), str(r.get("EventItemTitle") or ""))
            for r in rows
            if isinstance(r, dict)
        ]
        if out:
            return out
    return fallback_items


def apply_minutes_update(
    root: Path,
    meeting_date: str,
    *,
    minutes_url: str,
    minutes_text: str = "",
    pages: list[tuple[str, str]] | None = None,
    update_date: str,
    as_of_stamp: str,
    draft: bool | None = None,
    apply: bool = False,
    write_votes: bool = False,
) -> dict[str, object]:
    """Update the existing meeting and item files in place when minutes exist.

    If `minutes_url` is empty, leaves every file and state completely unchanged.
    When `pages` is supplied (from `read_pages()`), uses title-checked extraction
    and strict 11-seat tally validation.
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

    if draft is None:
        is_draft_flag = is_draft(pages) if pages else is_draft_minutes(minutes_text)
    else:
        is_draft_flag = draft
    m_status = "clerk_draft" if is_draft_flag else "approved"

    file_numbers = [str(f) for f in (meeting_rec.get("files") or [])]
    item_records: list[tuple[Path, dict]] = []
    agenda_numbers: list[str] = []
    agenda_pairs: list[tuple[str, str]] = []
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
            agenda_pairs.append((ag, str(rec.get("title") or "")))
            sections_by_agenda[ag] = str(rec.get("section") or "")

    structured_results: dict[str, dict] = {}
    if pages:
        structured_results = extract(pages, _agenda_items_from_raw(root, meeting_date, agenda_pairs))

    plain_text = minutes_text or "\n\n".join(text for _, text in (pages or []))
    plain_outcomes = parse_minutes_outcomes(
        plain_text,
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
        meeting_rec["minutes_status"] = "Draft" if is_draft_flag else "Final"
        meeting_rec["as_of"] = as_of_stamp
        meeting_rec["update"] = update_date
        note = format_meeting_update_note(
            meeting_date=meeting_date,
            update_date=update_date,
            prior_state=prior_meeting_state or "Outcome not posted",
            draft=is_draft_flag,
        )
        old_note = str(meeting_rec.get("update_note") or "").strip()
        meeting_rec["update_note"] = f"{old_note} {note}".strip() if old_note else note
        if apply:
            _write_lf(meeting_path, dump_record(meeting_rec))

    updated_items = 0
    matched_outcomes = 0
    updated_records: list[dict] = []

    for item_path, rec in item_records:
        ag = str(rec.get("agenda_number") or "").strip()
        found = structured_results.get(ag)
        outcome = plain_outcomes.get(ag)

        new_fields: dict = {}
        if found and found.get("actions"):
            new_fields = fields_for(found, m_status)
            matched_outcomes += 1
        elif outcome:
            matched_outcomes += 1
            tally_parsed = outcome.get("tally_parsed") or {}
            groups = tally_parsed.get("groups") or {} if isinstance(tally_parsed, dict) else {}
            new_fields = {
                "minutes_action": str(outcome.get("action_sentence") or ""),
                "minutes_tally": str(outcome.get("tally") or ""),
                "minutes_noes": ", ".join(groups.get("noes", [])),
                "minutes_absent": ", ".join(groups.get("absent", [])) or str(outcome.get("absent") or ""),
                "minutes_recused": ", ".join(groups.get("recused", [])),
                "minutes_abstain": ", ".join(groups.get("abstain", [])),
                "minutes_page": "",
                "minutes_motion": str(outcome.get("mover") or ""),
                "minutes_second": str(outcome.get("seconder") or ""),
                "minutes_motion_scope": "consent" if outcome.get("consent") else ("item" if outcome.get("mover") else ""),
                "minutes_status": m_status,
                "minutes_votes": outcome.get("votes") or {},
            }

        prior_state = str(rec.get("state") or "")
        old_fields = {k: rec.get(k, "" if k != "minutes_votes" else {}) for k in MINUTES_FIELDS}
        fields_changed = bool(new_fields) and old_fields != new_fields
        item_changed = (
            prior_state != STATE_RECORDED
            or str(rec.get("minutes_pdf") or "") != minutes_url
            or fields_changed
        )
        if not item_changed:
            updated_records.append(rec)
            continue

        rec["state"] = STATE_RECORDED
        rec["minutes_pdf"] = minutes_url
        rec["as_of"] = as_of_stamp
        rec["update"] = update_date
        if new_fields:
            rec.update(new_fields)
        note = format_item_update_note(
            meeting_date=meeting_date,
            update_date=update_date,
            prior_state=prior_state or "Outcome not posted",
            draft=is_draft_flag,
            agenda_number=ag,
            outcome=outcome,
        )
        old_note = str(rec.get("update_note") or "").strip()
        rec["update_note"] = f"{old_note} {note}".strip() if old_note else note
        if apply:
            _write_lf(item_path, dump_record(rec))
        updated_items += 1
        updated_records.append(rec)

    vote_notes: list[str] = []
    spot_check_path: str = ""
    if write_votes:
        vote_notes, spot_rows = update_votes_csv(
            root, updated_records, minutes_url=minutes_url, apply=apply
        )
        if apply and spot_rows:
            spot_check_path = str(
                write_spot_check_report(
                    root, meeting_date, spot_rows, minutes_url=minutes_url, draft=is_draft_flag
                )
            )

    return {
        "meeting": meeting_date,
        "changed": meeting_changed or updated_items > 0 or bool(vote_notes),
        "draft": is_draft_flag,
        "minutes_url": minutes_url,
        "items_total": len(item_records),
        "items_updated": updated_items,
        "outcomes_parsed": matched_outcomes,
        "vote_notes": vote_notes,
        "spot_check_path": spot_check_path,
        "applied": apply,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--meeting", required=True, help="Meeting date YYYY-MM-DD (must exist in content/meetings/).")
    parser.add_argument("--minutes-url", default="", help="Override minutes View.ashx URL instead of fetching MeetingDetail.aspx.")
    parser.add_argument("--minutes-pdf", type=Path, default=None, help="Local minutes PDF path (skips downloading minutes URL).")
    parser.add_argument("--minutes-text", type=Path, default=None, help="Local plain-text minutes file (skips PDF extraction).")
    parser.add_argument("--votes", action="store_true", help="Also derive money-item roll calls into data/votes.csv and research/vote-checks/<date>.md.")
    parser.add_argument("--apply", action="store_true", help="Write changes to content/meetings/, content/items/, and (with --votes) data/votes.csv.")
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

    pages: list[tuple[str, str]] | None = None
    minutes_text = ""
    if args.minutes_text:
        minutes_text = args.minutes_text.read_text(encoding="utf-8")
    elif args.minutes_pdf:
        pages = read_pages(args.minutes_pdf)
        minutes_text = pdf_to_text(args.minutes_pdf)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            pdf_path = Path(tmp) / "minutes.pdf"
            download_pdf(minutes_url, pdf_path)
            pages = read_pages(pdf_path)
            minutes_text = pdf_to_text(pdf_path)

    now = datetime.now(PACIFIC).replace(microsecond=0)
    summary = apply_minutes_update(
        ROOT,
        args.meeting,
        minutes_url=minutes_url,
        minutes_text=minutes_text,
        pages=pages,
        update_date=now.date().isoformat(),
        as_of_stamp=now.isoformat(),
        apply=args.apply,
        write_votes=args.votes,
    )
    mode = "APPLIED" if args.apply else "DRY RUN (pass --apply to write)"
    print(f"[{mode}] Meeting {summary['meeting']}:")
    print(f"  Minutes URL: {summary.get('minutes_url')}")
    print(f"  Draft minutes: {summary.get('draft')}")
    print(f"  Items matched in minutes: {summary.get('outcomes_parsed')} / {summary.get('items_total')}")
    print(f"  Items to update: {summary.get('items_updated')}")
    for note in summary.get("vote_notes") or []:
        print(f"  {note}")
    if summary.get("spot_check_path"):
        print(f"  Spot-check sheet: {summary['spot_check_path']}")
    if args.apply and summary.get("changed"):
        print("Next: python3 build.py && python3 scripts/lint_record_pages.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
