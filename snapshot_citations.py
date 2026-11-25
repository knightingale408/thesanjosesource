#!/usr/bin/env python3
"""
Snapshot every cited Legistar PDF and flag City reprints.

Usage (also reachable as `python3 build.py --snapshot-citations` and
`python3 build.py --check-citations`):

  python3 snapshot_citations.py snapshot            # fetch new citations, write data/snapshots/
  python3 snapshot_citations.py snapshot --refresh  # re-fetch and overwrite every snapshot
  python3 snapshot_citations.py check               # re-fetch, compare, fail on a reprint
  python3 snapshot_citations.py check --offline     # no network: manifest consistency only

A "citation" is a Legistar file link (View.ashx or a legistar.granicus.com
PDF) found in content/*.md or data/sources.csv. For each one this stores, in
data/snapshots/manifest.json: the SHA-256 of the file, its page count, a
SHA-256 of each page's extracted text, and the date fetched. The extracted
text itself goes in data/snapshots/text/<id>.txt (pages split by a form feed)
so a later check can show what changed. Nothing here is published: data/ is
excluded from the site upload.

Check mode re-downloads each file and reports, in plain English:
  * the file bytes changed (SHA-256 differs),
  * the page count changed,
  * cited pages that moved (same text, new page number),
  * pages whose text changed, with a short diff.
A change exits 1. A download that fails (403, timeout, offline) is a warning,
never a failure, and never overwrites a snapshot.

Text extraction uses pypdf if installed, else the `pdftotext` command. With
neither, the hash and a rough page count are still recorded and text is not.
"""

from __future__ import annotations

import argparse
import csv
import difflib
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import date
from html import unescape
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
CONTENT_DIR = ROOT / "content"
SOURCES_CSV = ROOT / "data" / "sources.csv"
SNAPSHOT_DIR = ROOT / "data" / "snapshots"
MANIFEST = SNAPSHOT_DIR / "manifest.json"
TEXT_DIR = SNAPSHOT_DIR / "text"

USER_AGENT = "Mozilla/5.0 (compatible; thesanjosesource-snapshot/1.0)"
TIMEOUT = 60
RETRIES = 2
MAX_BYTES = 200 * 1024 * 1024
MAX_PAGES_SHOWN = 10
MAX_DIFF_LINES = 30

URL_PATTERN = re.compile(r"https?://[^\s)\"'<>\]]+")
SHA256_PATTERN = re.compile(r"^[a-f0-9]{64}$")


# ---------------------------------------------------------------- citations

def rel(path: Path) -> str:
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def normalize_url(raw: str) -> str:
    return unescape(raw).rstrip(".,;:")


def is_legistar_file(url: str) -> bool:
    """True for a direct Legistar file, not a record or calendar page."""
    parts = urlparse(url)
    host = (parts.hostname or "").lower()
    path = parts.path.lower()
    if host == "sanjose.legistar.com":
        return path.endswith("/view.ashx")
    if host == "legistar.granicus.com":
        return path.endswith(".pdf")
    return False


def read_sources() -> tuple[list[str], list[dict[str, str]]]:
    if not SOURCES_CSV.exists():
        return [], []
    with SOURCES_CSV.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        return list(reader.fieldnames or []), list(reader)


def collect_citations() -> dict[str, dict]:
    """Map each cited Legistar file URL to where it is cited."""
    found: dict[str, dict] = {}

    def add(url: str, *, cited_in: str | None = None, source_id: str | None = None) -> None:
        url = normalize_url(url)
        if not is_legistar_file(url):
            return
        entry = found.setdefault(url, {"cited_in": set(), "source_ids": set()})
        if cited_in:
            entry["cited_in"].add(cited_in)
        if source_id:
            entry["source_ids"].add(source_id)

    if CONTENT_DIR.is_dir():
        for path in sorted(CONTENT_DIR.glob("*.md")):
            for match in URL_PATTERN.finditer(path.read_text(encoding="utf-8")):
                add(match.group(0), cited_in=rel(path))
    _, rows = read_sources()
    for row in rows:
        add(row.get("source_document_url", ""), source_id=row.get("source_id", ""))
    return found


def snapshot_id(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]


# -------------------------------------------------------------------- fetch

@dataclass
class Fetched:
    data: bytes | None = None
    error: str = ""


def fetch(url: str) -> Fetched:
    last = ""
    for attempt in range(RETRIES + 1):
        try:
            req = Request(url, headers={"User-Agent": USER_AGENT})
            with urlopen(req, timeout=TIMEOUT) as resp:
                data = resp.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                return Fetched(error="file larger than 200 MB, skipped")
            if not data.startswith(b"%PDF"):
                return Fetched(error="response is not a PDF (the City may have returned an error page)")
            return Fetched(data=data)
        except HTTPError as exc:
            last = f"HTTP {exc.code}"
            if exc.code in (400, 401, 403, 404, 410):
                break
        except (URLError, TimeoutError, OSError) as exc:
            last = f"network error: {getattr(exc, 'reason', exc)}"
        if attempt < RETRIES:
            time.sleep(2 * (attempt + 1))
    return Fetched(error=last)


# --------------------------------------------------------------- extraction

def normalize_page_text(text: str) -> str:
    lines = (re.sub(r"\s+", " ", line).strip() for line in text.splitlines())
    return "\n".join(line for line in lines if line)


def extract_pages(data: bytes) -> tuple[list[str] | None, int, str]:
    """Return (page texts or None, page count, note). Never raises."""
    try:
        from pypdf import PdfReader  # type: ignore

        reader = PdfReader(io.BytesIO(data))
        pages = []
        for page in reader.pages:
            try:
                pages.append(normalize_page_text(page.extract_text() or ""))
            except Exception:  # one bad page must not hide the rest
                pages.append("")
        return pages, len(pages), ""
    except ImportError:
        pass
    except Exception as exc:
        return None, rough_page_count(data), f"pypdf could not read the file ({exc.__class__.__name__})"

    if shutil.which("pdftotext"):
        try:
            out = subprocess.run(
                ["pdftotext", "-layout", "-", "-"], input=data, capture_output=True, timeout=120, check=True
            ).stdout.decode("utf-8", "replace")
            pages = [normalize_page_text(p) for p in out.split("\f")]
            if pages and not pages[-1]:
                pages.pop()
            return pages, len(pages), ""
        except (subprocess.SubprocessError, OSError) as exc:
            return None, rough_page_count(data), f"pdftotext failed ({exc.__class__.__name__})"
    return None, rough_page_count(data), "no PDF text extractor (install pypdf); hash and page count only"


def rough_page_count(data: bytes) -> int:
    return len(re.findall(rb"/Type\s*/Page(?![s\w])", data))


# ------------------------------------------------------------------ records

def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build_record(url: str, data: bytes, today: str) -> tuple[dict, list[str] | None, str]:
    pages, count, note = extract_pages(data)
    record = {
        "url": url,
        "sha256": sha256_hex(data),
        "bytes": len(data),
        "page_count": count,
        "page_sha256": [sha256_hex(p.encode("utf-8")) for p in pages] if pages is not None else [],
        "text_extracted": pages is not None,
        "fetched_at": today,
    }
    return record, pages, note


def load_manifest() -> dict:
    if not MANIFEST.exists():
        return {"version": 1, "snapshots": {}}
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def save_manifest(manifest: dict) -> None:
    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def text_path(url: str) -> Path:
    return TEXT_DIR / f"{snapshot_id(url)}.txt"


def save_text(url: str, pages: list[str]) -> None:
    TEXT_DIR.mkdir(parents=True, exist_ok=True)
    text_path(url).write_text("\f".join(pages), encoding="utf-8")


def load_text(url: str) -> list[str] | None:
    path = text_path(url)
    return path.read_text(encoding="utf-8").split("\f") if path.exists() else None


# --------------------------------------------------------------------- diff

@dataclass
class Diff:
    bytes_changed: bool = False
    old_pages: int = 0
    new_pages: int = 0
    moved: list[tuple[int, int, int]] = field(default_factory=list)  # old start, new start, length
    changed: list[tuple[int | None, int | None, list[str]]] = field(default_factory=list)
    text_compared: bool = True

    @property
    def page_count_changed(self) -> bool:
        return self.old_pages != self.new_pages

    @property
    def text_changed(self) -> bool:
        return bool(self.moved or self.changed)

    @property
    def any_change(self) -> bool:
        return self.bytes_changed or self.page_count_changed or self.text_changed


def _page_diff(old: str, new: str) -> list[str]:
    lines = list(difflib.unified_diff(old.splitlines(), new.splitlines(), "old", "new", lineterm="", n=0))
    lines = [ln for ln in lines if not ln.startswith(("---", "+++", "@@"))]
    if len(lines) > MAX_DIFF_LINES:
        lines = lines[:MAX_DIFF_LINES] + [f"... {len(lines) - MAX_DIFF_LINES} more changed lines"]
    return lines


def compare(
    old_record: dict,
    old_pages: list[str] | None,
    new_sha: str,
    new_pages: list[str] | None,
    new_page_count: int,
) -> Diff:
    """Compare a stored snapshot with a fresh download. Page numbers are 1-based."""
    diff = Diff(
        bytes_changed=old_record.get("sha256") != new_sha,
        old_pages=int(old_record.get("page_count", 0)),
        new_pages=new_page_count,
    )
    old_hashes = list(old_record.get("page_sha256") or [])
    if new_pages is None or not old_hashes:
        diff.text_compared = False
        return diff
    new_hashes = [sha256_hex(p.encode("utf-8")) for p in new_pages]

    matcher = difflib.SequenceMatcher(a=old_hashes, b=new_hashes, autojunk=False)
    for tag, a0, a1, b0, b1 in matcher.get_opcodes():
        if tag == "equal":
            if a0 != b0:
                diff.moved.append((a0 + 1, b0 + 1, a1 - a0))
            continue
        # Pair pages in order inside a replaced block; the rest were added or removed.
        for i in range(max(a1 - a0, b1 - b0)):
            ai = a0 + i if a0 + i < a1 else None
            bi = b0 + i if b0 + i < b1 else None
            old_text = old_pages[ai] if old_pages is not None and ai is not None and ai < len(old_pages) else ""
            new_text = new_pages[bi] if bi is not None else ""
            diff.changed.append(
                (None if ai is None else ai + 1, None if bi is None else bi + 1, _page_diff(old_text, new_text))
            )
    return diff


def format_diff(url: str, diff: Diff) -> str:
    out = [f"REPRINT DETECTED: {url}"]
    if diff.bytes_changed and not diff.text_changed and not diff.page_count_changed and diff.text_compared:
        out.append("  File bytes changed (SHA-256 differs) but page count and every page's text match.")
        out.append("  Likely a re-render. Confirm no figure moved, then refresh the snapshot.")
    elif diff.bytes_changed:
        out.append("  File bytes changed (SHA-256 differs).")
    if diff.page_count_changed:
        out.append(f"  Page count: {diff.old_pages} -> {diff.new_pages}.")
    if not diff.text_compared:
        out.append("  Page text was not compared (no stored text or no PDF text extractor).")
    for old_start, new_start, length in diff.moved:
        span = (lambda s: f"p. {s}" if length == 1 else f"pp. {s}-{s + length - 1}")
        out.append(f"  Citations to {span(old_start)} now point at different text; the same text is {span(new_start)}.")
    for old_p, new_p, lines in diff.changed[:MAX_PAGES_SHOWN]:
        if old_p is not None and new_p is not None:
            label = f"old p. {old_p} / new p. {new_p}" if old_p != new_p else f"p. {old_p}"
            out.append(f"  Text changed on {label}:")
        elif new_p is not None:
            out.append(f"  New page {new_p} (not in the stored copy):")
        else:
            out.append(f"  Old page {old_p} is gone:")
        out.extend(f"    {ln}" for ln in lines)
    if len(diff.changed) > MAX_PAGES_SHOWN:
        out.append(f"  ... {len(diff.changed) - MAX_PAGES_SHOWN} more changed pages")
    return "\n".join(out)


# ------------------------------------------------------------- sources.csv

def sync_sources_csv(manifest: dict) -> int:
    """Fill an empty document_sha256 from the snapshot. Never overwrites one."""
    fields, rows = read_sources()
    if "document_sha256" not in fields:
        return 0
    filled = 0
    for row in rows:
        rec = manifest["snapshots"].get(normalize_url(row.get("source_document_url", "")))
        if rec and not row.get("document_sha256"):
            row["document_sha256"] = rec["sha256"]
            filled += 1
    if filled:
        with SOURCES_CSV.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    return filled


def manifest_problems(manifest: dict, citations: dict[str, dict]) -> tuple[list[str], list[str]]:
    """Offline checks. Returns (errors, warnings)."""
    errors: list[str] = []
    warnings: list[str] = []
    snaps = manifest.get("snapshots", {})
    for url, rec in snaps.items():
        if not SHA256_PATTERN.match(rec.get("sha256", "")):
            errors.append(f"{url}: snapshot has no valid SHA-256")
        if rec.get("text_extracted") and not text_path(url).exists():
            errors.append(f"{url}: stored page text is missing ({rel(text_path(url))})")
    _, rows = read_sources()
    for row in rows:
        url = normalize_url(row.get("source_document_url", ""))
        stored, rec = row.get("document_sha256", ""), snaps.get(url)
        if rec and stored and stored != rec["sha256"]:
            errors.append(
                f"{row.get('source_id')}: data/sources.csv document_sha256 {stored[:12]}... "
                f"differs from the snapshot {rec['sha256'][:12]}..."
            )
        page_end = row.get("page_end") or row.get("page_start")
        if rec and page_end and page_end.isdigit() and rec.get("page_count") and int(page_end) > rec["page_count"]:
            errors.append(f"{row.get('source_id')}: cites p. {page_end} but the snapshot has {rec['page_count']} pages")
    missing = sorted(u for u in citations if u not in snaps)
    if missing:
        warnings.append(
            f"{len(missing)} cited Legistar file(s) have no snapshot yet "
            "(run: python3 build.py --snapshot-citations): " + "; ".join(missing[:5]) + (" ..." if len(missing) > 5 else "")
        )
    return errors, warnings


# ----------------------------------------------------------------- commands

def cmd_snapshot(refresh: bool, fetcher=fetch) -> int:
    manifest = load_manifest()
    citations = collect_citations()
    today = date.today().isoformat()
    added = skipped = failed = 0
    for url in sorted(citations):
        if url in manifest["snapshots"] and not refresh:
            continue
        print(f"Fetching {url}")
        got = fetcher(url)
        if got.data is None:
            failed += 1
            print(f"  warning: not snapshotted: {got.error}", file=sys.stderr)
            continue
        record, pages, note = build_record(url, got.data, today)
        record["cited_in"] = sorted(citations[url]["cited_in"])
        record["source_ids"] = sorted(citations[url]["source_ids"])
        manifest["snapshots"][url] = record
        if pages is not None:
            save_text(url, pages)
        if note:
            print(f"  note: {note}", file=sys.stderr)
        added += 1
        print(f"  sha256 {record['sha256']}  pages {record['page_count']}")
    for url, rec in manifest["snapshots"].items():  # keep citation lists current
        if url in citations:
            rec["cited_in"] = sorted(citations[url]["cited_in"])
            rec["source_ids"] = sorted(citations[url]["source_ids"])
    save_manifest(manifest)
    filled = sync_sources_csv(manifest)
    print(
        f"Snapshots: {added} saved, {failed} could not be fetched, {len(manifest['snapshots'])} total. "
        f"{filled} empty document_sha256 value(s) filled in data/sources.csv."
    )
    return 0


def cmd_check(offline: bool, strict: bool, fetcher=fetch) -> int:
    manifest = load_manifest()
    citations = collect_citations()
    errors, warnings = manifest_problems(manifest, citations)
    reprints = 0
    unreachable = 0
    if not offline:
        today = date.today().isoformat()
        for url, rec in sorted(manifest["snapshots"].items()):
            if url not in citations:
                continue
            got = fetcher(url)
            if got.data is None:
                unreachable += 1
                warnings.append(f"{url}: could not re-check ({got.error})")
                continue
            new_rec, new_pages, _ = build_record(url, got.data, today)
            diff = compare(rec, load_text(url), new_rec["sha256"], new_pages, new_rec["page_count"])
            if diff.any_change:
                reprints += 1
                print(format_diff(url, diff))
                print(f"  Cited in: {', '.join(rec.get('cited_in', []) + rec.get('source_ids', [])) or 'n/a'}")
                print("  After reviewing: python3 build.py --snapshot-citations --refresh, then log a correction if a cited page changed.\n")
    for msg in errors:
        print(f"::error::{msg}")
    for msg in warnings:
        print(f"::warning::{msg}")
    if strict:
        errors += warnings
    print(
        f"Checked {len(manifest['snapshots'])} snapshot(s): {reprints} reprint(s), "
        f"{unreachable} unreachable, {len(errors)} error(s), {len(warnings)} warning(s)."
    )
    return 1 if (reprints or errors) else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    snap = sub.add_parser("snapshot", help="download cited PDFs and record hashes")
    snap.add_argument("--refresh", action="store_true", help="re-fetch and overwrite existing snapshots")
    chk = sub.add_parser("check", help="re-fetch cited PDFs and flag reprints")
    chk.add_argument("--offline", action="store_true", help="skip downloads; check the manifest only")
    chk.add_argument("--strict", action="store_true", help="treat warnings (unsnapshotted citations) as errors")
    args = parser.parse_args(argv)
    if args.command == "snapshot":
        return cmd_snapshot(args.refresh)
    return cmd_check(args.offline, args.strict)


if __name__ == "__main__":
    raise SystemExit(main())
