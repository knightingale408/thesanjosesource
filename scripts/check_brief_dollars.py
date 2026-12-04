#!/usr/bin/env python3
"""Refuse a brief that states a dollar figure with no accepted decision row.

Every dollar a brief states (from Brief #6 on) must be listed in the
`brief_amounts` of a row in data/decisions.csv for that brief, and that row
must be accepted. A brief whose dollars live only in prose leaves nothing to
append the Council's action to. Brief #6 is the first brief under this rule.

- No row lists the figure            -> error (the build refuses).
- A row lists it, but none accepted  -> error, except for briefs in
  GRANDFATHERED_PENDING (published before the ledger existed), which warn
  until Jay accepts their rows.
- Briefs before LEDGER_START_BRIEF and unnumbered Updates are not checked.

The same run checks the ledger itself: Legistar link format, review status,
and that a recorded Council action has a source.

Usage: python3 scripts/check_brief_dollars.py [repo_root]
Exit code 1 on any error. build.py runs this first and stops on failure.
"""
import csv
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from check_links import legistar_format_errors  # noqa: E402

LEDGER_START_BRIEF = 6
GRANDFATHERED_PENDING = {6}
ACCEPTED = {"accepted", "accepted_with_edits"}
STATUSES = ACCEPTED | {"pending_review", "needs_more_evidence", "rejected"}
REQUIRED = ("decision_id", "brief", "meeting_date", "file_numbers", "record_url",
            "source_pages", "amount_label", "brief_amounts", "review_status")

DOLLAR = re.compile(r"\$\d[\d,]*(?:\.\d+)?(?:\s(?:million|billion))?")


def dollars_in(text: str) -> set[str]:
    """Dollar figures as written, minus trailing punctuation ("$5,430,576," -> "$5,430,576")."""
    return {m.group(0).rstrip(",.") for m in DOLLAR.finditer(text)}


def load_ledger(repo: Path) -> list[dict]:
    path = repo / "data" / "decisions.csv"
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def check(repo: Path) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    rows = load_ledger(repo)

    seen = set()
    for i, row in enumerate(rows, start=2):
        where = f"decisions.csv row {i} ({row.get('decision_id') or '?'})"
        for field in REQUIRED:
            if not (row.get(field) or "").strip():
                errors.append(f"{where}: '{field}' is empty")
        if row.get("decision_id") in seen:
            errors.append(f"{where}: duplicate decision_id")
        seen.add(row.get("decision_id"))
        if (row.get("review_status") or "") not in STATUSES:
            errors.append(f"{where}: unknown review_status '{row.get('review_status')}'")
        for field in ("record_url", "action_source_url"):
            for problem in legistar_format_errors((row.get(field) or "").strip()):
                errors.append(f"{where}: '{field}': {problem}")
        if (row.get("council_action") or "").strip():
            if not (row.get("action_source_url") or "").strip():
                errors.append(f"{where}: council_action is filled but action_source_url is empty")
            if not (row.get("action_recorded_at") or "").strip():
                errors.append(f"{where}: council_action is filled but action_recorded_at is empty")

    by_brief: dict[str, list[dict]] = {}
    for row in rows:
        by_brief.setdefault((row.get("brief") or "").strip(), []).append(row)

    for path in sorted((repo / "content").glob("brief-*.md")):
        m = re.fullmatch(r"brief-(\d+)\.md", path.name)
        if not m or int(m.group(1)) < LEDGER_START_BRIEF:
            continue
        n = int(m.group(1))
        text = path.read_text(encoding="utf-8")
        brief_rows = [r for r in by_brief.get(str(n), []) if r.get("review_status") != "rejected"]
        for row in brief_rows:
            for amount in filter(None, (a.strip() for a in (row.get("brief_amounts") or "").split("|"))):
                if amount not in text:
                    errors.append(f"brief-{n}: ledger row {row['decision_id']} lists {amount}, which the brief does not state")
        for amount in sorted(dollars_in(text)):
            covering = [r for r in brief_rows
                        if amount in {a.strip() for a in (r.get("brief_amounts") or "").split("|")}]
            if not covering:
                errors.append(f"brief-{n}: states {amount} with no row in data/decisions.csv")
            elif not any(r.get("review_status") in ACCEPTED for r in covering):
                ids = ", ".join(r["decision_id"] for r in covering)
                msg = f"brief-{n}: {amount} is on row {ids}, which is not accepted yet"
                (warnings if n in GRANDFATHERED_PENDING else errors).append(msg)
    return errors, warnings


def main(argv: list[str]) -> int:
    repo = Path(argv[1]) if len(argv) > 1 else Path(__file__).resolve().parent.parent
    errors, warnings = check(repo)
    for w in warnings:
        print(f"WARNING: {w}")
    for e in errors:
        print(f"ERROR: {e}", file=sys.stderr)
    if errors:
        print(f"Dollar ledger check failed: {len(errors)} error(s).", file=sys.stderr)
        return 1
    print(f"Dollar ledger check passed ({len(warnings)} warning(s)).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
