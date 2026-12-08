"""Read the City Clerk's minutes for a Council meeting and quote each item's action.

The minutes are the vote record. Legistar's data feed often has no action
name and no vote rows for weeks after a meeting, while the Clerk's minutes
already say what happened (docs/RECORD-SITE.md, step 7). This module finds
each agenda item in the minutes text and keeps, as quotes:

- every "Action:" paragraph of the item, word for word
- the vote tally printed at the end of it, for example "(11-0-0)" or
  "(8-2-0-1; Noes: Kamei, Doan; Recused: Foley)"
- the motion and second, from the item's own action or, for an item adopted
  on the consent calendar, from the consent calendar's action
- the printed page number ("[Page 4]") where the action starts

Nothing here writes a sentence of its own. A tally that doesn't add up to
the 11 seats, or names that don't match the counts, still gets quoted, but
no per-member vote is derived from it.

The parser is plain text. Only read_pages() needs pypdf.
"""

from __future__ import annotations

import re
from pathlib import Path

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


def read_pages(path: Path) -> list[tuple[str, str]]:
    """Return (printed page number, text) for each page before the closed session."""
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


def is_draft(pages: list[tuple[str, str]]) -> bool:
    first = pages[0][1] if pages else ""
    return bool(re.search(r"\bDraft Minutes\b", first, re.IGNORECASE))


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
    """Split a printed tally into counts and named groups, and check it."""
    match = TALLY.search(raw)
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
    """Per-member votes, only when every non-yes member is named and known."""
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


def _find_headers(lines: list[tuple[str, str]], items: list[tuple[str, str]]) -> dict[str, int]:
    """Line index of each agenda item's heading.

    A heading is a line that starts with the agenda number. The words after
    it must match the start of the item's title, so a line such as
    "9.10 of Title 9" inside another item is never taken for item 9.10.
    """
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
    """Each "Action:" paragraph in a block, up to and including its tally."""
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
            text = text[len("Action:"):].strip()
        actions.append({"text": text, "page": block[start][0], "tally": tally})
    return actions


def _consent_motion(lines: list[tuple[str, str]], first_consent: int | None) -> dict:
    """The consent calendar's motion, which applies to items adopted on consent."""
    if first_consent is None:
        return {}
    window = lines[max(0, first_consent - 40):first_consent]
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
    """Map agenda number -> what the minutes record for it.

    items: every (agenda number, title) on the meeting's agenda, so each
    item's text stops where the next item starts. Only numbers like "2.8".
    """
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


def outcome_word(action_text: str) -> str:
    """The first outcome word the action itself uses, for data/votes.csv."""
    lowered = action_text.lower()
    hits = [(lowered.find(w), w) for w in OUTCOME_WORDS if w in lowered]
    return min(hits)[1] if hits else ""
