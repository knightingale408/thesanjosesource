#!/usr/bin/env python3
"""Extract a traceable Contract & Vendor Index from item record pages.

Reads `content/items/*.md` and extracts municipal vendors/counterparties and
verbatim dollar amounts directly from the official staff recommendation and
fiscal quotes — never inventing totals or altering City wording.

Outputs (opt-in via flags so no public files change unless requested):
- `--json-out public-data/vendors.json`: structured JSON grouped by vendor
- `--csv-out data/vendors.csv`: flat one-row-per-file CSV for open data export
- Default (no output flag): prints a concise summary table to stdout

Usage:
    python3 scripts/build_vendors.py
    python3 scripts/build_vendors.py --json-out public-data/vendors.json --csv-out data/vendors.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

from record_lib import load_record  # noqa: E402
from select_brief import first_sentence  # noqa: E402

SITE = "https://thesanjosesource.com"

DOLLAR_RE = re.compile(r"\$\d[\d,]*(?:\.\d+)?(?:\s(?:million|billion))?", re.IGNORECASE)

# Matches San José contract/agreement counterparty phrasing inside staff recommendations.
_CORP_SUFFIX = r"(?:,\s*(?:Inc\.|LLC|LLP|Corp\.|L\.P\.|P\.C\.|Incorporated|Corporation|Company|Authority|Group))?"
_DBA = r"(?:\s+dba\s+[A-Z][A-Za-z0-9&'’.\- ]{1,50})?"

_VENDOR_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"(?i:\bbetween\s+the\s+City(?:\s+of\s+San\s+Jos[eé])?\s+and\s+(?:the\s+)?)"
        r"(?P<vendor>[A-Z][A-Za-z0-9&'’.\- ]{2,80}?" + _CORP_SUFFIX + _DBA + r")"
        r"(?=\s*(?:\(|,\s*(?i:for|to|in|from|through|beginning|ending|increasing|as|on|under|with)\b|\s+(?i:for|to|in|from|through|beginning|ending|under|at)\b|[.;:]))"
    ),
    re.compile(
        r"(?i:\b(?:agreement|contract|purchase\s+order(?:\s+OP\s+\d+)?|grant\s+agreement|master\s+(?:consultant\s+)?agreement|lease|concession\s+agreement)\s+with\s+(?:the\s+)?)"
        r"(?P<vendor>[A-Z][A-Za-z0-9&'’.\- ]{2,80}?" + _CORP_SUFFIX + _DBA + r")"
        r"(?=\s*(?:\(|,\s*(?i:for|to|in|from|through|beginning|ending|increasing|as|on|under|with)\b|\s+(?i:for|to|in|from|through|beginning|ending|under|at)\b|[.;:]))"
    ),
)

_NON_VENDORS = {
    "the city",
    "city of san jose",
    "city of san josé",
    "the city of san jose",
    "the city of san josé",
    "san jose",
    "san josé",
    "each",
    "various",
    "multiple",
}


def _clean_vendor(name: str) -> str:
    cleaned = re.sub(r"\s+", " ", (name or "").strip()).strip(" ,;:")
    # Keep abbreviation period on Inc., Corp., L.P., P.C.; strip plain trailing period.
    if cleaned.endswith(".") and not re.search(r"\b(?:Inc|Corp|L\.P|P\.C)\.$", cleaned):
        cleaned = cleaned[:-1].strip()
    cleaned = re.sub(r"\s+(?:to|for|in|under|from|through)$", "", cleaned, flags=re.IGNORECASE).strip(" ,;:")
    return cleaned


def _vendor_slug(name: str) -> str:
    base = re.sub(r"\b(?:inc|llc|llp|corp|incorporated|corporation|l\.p)\b\.?", "", name.lower())
    slug = re.sub(r"[^a-z0-9]+", "-", base).strip("-")
    return slug or "unknown"


def _parse_dollar_value(token: str) -> float:
    low = token.lower().replace("$", "").replace(",", "").strip()
    mult = 1.0
    if low.endswith("billion"):
        mult = 1_000_000_000.0
        low = low[: -len("billion")].strip()
    elif low.endswith("million"):
        mult = 1_000_000.0
        low = low[: -len("million")].strip()
    try:
        return float(low) * mult
    except ValueError:
        return 0.0


def extract_vendors_from_text(text: str) -> list[str]:
    """Extract unique vendor/counterparty names from a recommendation quote."""
    found: list[str] = []
    seen_slugs: set[str] = set()
    flat = " ".join((text or "").split())
    for pat in _VENDOR_PATTERNS:
        for m in pat.finditer(flat):
            cand = _clean_vendor(m.group("vendor"))
            if len(cand) < 3 or cand.lower() in _NON_VENDORS:
                continue
            if cand.lower().startswith("the association of ") or cand.lower().startswith("association of "):
                # Collective bargaining units are labor agreements, still valid counterparties
                pass
            slug = _vendor_slug(cand)
            if slug not in seen_slugs:
                seen_slugs.add(slug)
                found.append(cand)
    return found


def build_vendor_index(repo: Path) -> dict[str, object]:
    """Scan content/items/*.md and return structured vendor index + flat rows."""
    items_dir = repo / "content" / "items"
    by_slug: dict[str, dict] = {}
    flat_rows: list[dict] = []

    if not items_dir.is_dir():
        return {"vendor_count": 0, "record_count": 0, "vendors": [], "rows": []}

    for path in sorted(items_dir.glob("*.md")):
        rec = load_record(path.read_text(encoding="utf-8"))
        recommendation = str(rec.get("recommendation") or "")
        fiscal = str(rec.get("fiscal") or "")
        vendors = extract_vendors_from_text(recommendation)
        if not vendors:
            continue

        rec_dollars = list(
            dict.fromkeys(m.group(0).rstrip(",.") for m in DOLLAR_RE.finditer(recommendation))
        )
        fiscal_dollars = list(
            dict.fromkeys(m.group(0).rstrip(",.") for m in DOLLAR_RE.finditer(fiscal))
        )
        # Prefer recommendation dollars (contract cap); fall back to fiscal if recommendation states none.
        stated_dollars = rec_dollars or fiscal_dollars
        max_stated = max((_parse_dollar_value(d) for d in stated_dollars), default=0.0)
        file_no = str(rec.get("file") or path.stem)
        meeting = str(rec.get("meeting") or "")
        state = str(rec.get("state") or "")
        item_url = f"{SITE}/items/{file_no}/"

        for vendor in vendors:
            slug = _vendor_slug(vendor)
            entry = {
                "vendor": vendor,
                "vendor_slug": slug,
                "file": file_no,
                "meeting": meeting,
                "agenda_number": str(rec.get("agenda_number") or ""),
                "state": state,
                "title": str(rec.get("title") or ""),
                "stated_dollars": stated_dollars,
                "max_stated_dollar": max_stated,
                "summary": first_sentence(recommendation),
                "item_url": item_url,
                "memo_pdf": str(rec.get("memo_pdf") or ""),
                "legistar_url": str(rec.get("legistar_url") or ""),
            }
            flat_rows.append(entry)

            bucket = by_slug.setdefault(
                slug,
                {
                    "slug": slug,
                    "name": vendor,
                    "item_count": 0,
                    "max_stated_dollar": 0.0,
                    "meetings": set(),
                    "items": [],
                },
            )
            bucket["item_count"] += 1
            bucket["max_stated_dollar"] = max(bucket["max_stated_dollar"], max_stated)
            if meeting:
                bucket["meetings"].add(meeting)
            bucket["items"].append(
                {
                    "file": file_no,
                    "meeting": meeting,
                    "state": state,
                    "stated_dollars": stated_dollars,
                    "item_url": item_url,
                    "memo_pdf": entry["memo_pdf"],
                    "title": entry["title"],
                }
            )

    vendors_list = []
    for bucket in sorted(
        by_slug.values(),
        key=lambda b: (-b["max_stated_dollar"], -b["item_count"], b["name"].lower()),
    ):
        vendors_list.append(
            {
                "slug": bucket["slug"],
                "name": bucket["name"],
                "item_count": bucket["item_count"],
                "max_stated_dollar": bucket["max_stated_dollar"],
                "meetings": sorted(bucket["meetings"]),
                "items": bucket["items"],
            }
        )

    return {
        "vendor_count": len(vendors_list),
        "record_count": len(flat_rows),
        "vendors": vendors_list,
        "rows": flat_rows,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", nargs="?", type=Path, default=ROOT)
    parser.add_argument("--json-out", type=Path, default=None, help="Write grouped vendor JSON here.")
    parser.add_argument("--csv-out", type=Path, default=None, help="Write flat vendor CSV here.")
    args = parser.parse_args(argv)

    index = build_vendor_index(args.repo)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        payload = {k: index[k] for k in ("vendor_count", "record_count", "vendors")}
        with args.json_out.open("w", encoding="utf-8", newline="\n") as fh:
            json.dump(payload, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        print(f"Wrote {args.json_out} ({index['vendor_count']} vendors, {index['record_count']} records).")

    if args.csv_out:
        args.csv_out.parent.mkdir(parents=True, exist_ok=True)
        fields = [
            "vendor",
            "vendor_slug",
            "file",
            "meeting",
            "agenda_number",
            "state",
            "stated_dollars",
            "item_url",
            "memo_pdf",
            "legistar_url",
        ]
        with args.csv_out.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
            writer.writeheader()
            for r in index["rows"]:
                writer.writerow(
                    {
                        **{k: r.get(k, "") for k in fields},
                        "stated_dollars": " | ".join(r.get("stated_dollars") or []),
                    }
                )
        print(f"Wrote {args.csv_out} ({len(index['rows'])} row(s)).")

    if not args.json_out and not args.csv_out:
        print(f"Vendor index: {index['vendor_count']} vendor(s) across {index['record_count']} item record(s):")
        for v in index["vendors"][:20]:
            top = f"${v['max_stated_dollar']:,.0f}" if v["max_stated_dollar"] else "no $ cap stated"
            files = ", ".join(it["file"] for it in v["items"])
            print(f"  - {v['name']} ({v['item_count']} file: {files}; max stated: {top})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
