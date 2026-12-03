#!/usr/bin/env python3
"""
Pre-publish link checker for a single source file (markdown or HTML).

Usage:
  python check_links.py content/brief-2.md
  python check_links.py brief/2/index.html

Extracts URLs from markdown [text](url) and HTML href attributes, flags
San José Legistar links that omit a GUID, and verifies HTTP status codes.
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from dataclasses import dataclass, field
from html import unescape
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, unquote, urlparse
from urllib.request import Request, urlopen

USER_AGENT = "Mozilla/5.0 (compatible; thesanjosesource-link-check/1.0)"
DEFAULT_TIMEOUT = 30
SKIP_SCHEMES = {"mailto", "tel", "javascript", "data", "blob"}

MARKDOWN_LINK = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
HTML_HREF = re.compile(
    r"""href\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""",
    re.IGNORECASE,
)


@dataclass
class LinkResult:
    url: str
    ok: bool = False
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    status: str = "—"

    @property
    def has_warning(self) -> bool:
        return bool(self.warnings)

    @property
    def has_error(self) -> bool:
        return bool(self.errors)


def extract_urls(text: str) -> list[str]:
    found: list[str] = []
    for match in MARKDOWN_LINK.finditer(text):
        found.append(strip_url_wrapper(match.group(1)))
    for match in HTML_HREF.finditer(text):
        href = match.group(1) or match.group(2) or match.group(3) or ""
        found.append(strip_url_wrapper(href))
    # Preserve first-seen order, dedupe
    seen: set[str] = set()
    unique: list[str] = []
    for url in found:
        if not url or url in seen:
            continue
        seen.add(url)
        unique.append(url)
    return unique


def strip_url_wrapper(raw: str) -> str:
    url = unescape(raw.strip())
    if url.startswith("<") and url.endswith(">"):
        url = url[1:-1].strip()
    return unquote(url)


def should_skip_http(url: str) -> bool:
    if url.startswith("#"):
        return True
    parsed = urlparse(url)
    if not parsed.scheme:
        return True
    if parsed.scheme.lower() in SKIP_SCHEMES:
        return True
    return False


def legistar_format_errors(url: str) -> list[str]:
    """Public Legistar links must be the website page, not the Web API id.

    HTML stores query separators as &amp;. Callers must unescape first
    (strip_url_wrapper does) or every GUID looks missing.
    """
    errors: list[str] = []
    lower = url.lower()
    if "webapi.legistar.com" in lower:
        errors.append(
            "Legistar Web API link (webapi.legistar.com). Public pages use the "
            "website ID and GUID from LegislationDetail.aspx or View.ashx. "
            'API MatterId links open "Invalid parameters!".'
        )
    parsed = urlparse(url)
    qs = parse_qs(parsed.query, keep_blank_values=True)
    has_guid = any(k.lower() == "guid" for k in qs)
    if "legislationdetail.aspx" in lower:
        has_id = any(k.lower() == "id" for k in qs)
        if has_id and not has_guid:
            errors.append(
                'Legistar "Invalid parameters!" risk: LegislationDetail.aspx has ID '
                "but no GUID. Use the website URL from the City record."
            )
    if "view.ashx" in lower and not has_guid:
        errors.append(
            "View.ashx link has no GUID. Use the website URL from the meeting page."
        )
    return errors


def legistar_meeting_link_warnings(url: str) -> list[str]:
    """Meeting pages should use the website ID and GUID, not the LEGID form.

    MeetingDetail.aspx?LEGID=…&GID=317 still opens the meeting, so this is a
    warning for now. brief-1, the record pages and tools/legistar_pull.py
    still use LEGID; promote this to an error once those are switched.
    """
    lower = url.lower()
    if "meetingdetail.aspx" not in lower:
        return []
    qs = parse_qs(urlparse(url).query, keep_blank_values=True)
    keys = {k.lower() for k in qs}
    if "id" in keys and "guid" in keys:
        return []
    return [
        "MeetingDetail.aspx link without the website ID and GUID (LEGID form). "
        "Use MeetingDetail.aspx?ID=…&GUID=… from the meeting page."
    ]


def request_url(url: str) -> str:
    """Re-encode characters (spaces, accents) that extract_urls decoded, so
    urlopen accepts the URL. Reserved characters and existing escapes stay."""
    return quote(url, safe=":/?#[]@!$&'()*+,;=%~")


def http_check(url: str, timeout: int) -> tuple[str, list[str], list[str]]:
    """Returns (status_label, warnings, errors)."""
    warnings: list[str] = []
    errors: list[str] = []
    req = Request(
        request_url(url),
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/pdf,*/*",
        },
        method="GET",
    )
    try:
        with urlopen(req, timeout=timeout) as resp:
            code = resp.getcode()
            if code is None:
                code = resp.status
            if 200 <= code <= 299:
                return f"{code} OK", warnings, errors
            if code in (403, 429):
                warnings.append(f"HTTP {code} (often a bot block; verify in a browser)")
                return f"{code}", warnings, errors
            errors.append(f"HTTP {code}")
            return f"{code}", warnings, errors
    except HTTPError as exc:
        code = exc.code
        if code in (403, 429):
            warnings.append(f"HTTP {code} (often a bot block; verify in a browser)")
            return f"{code}", warnings, errors
        if code == 404:
            errors.append("HTTP 404 Not Found")
        else:
            errors.append(f"HTTP {code}")
        return f"{code}", warnings, errors
    except URLError as exc:
        errors.append(f"Request failed: {exc.reason}")
        return "failed", warnings, errors
    except TimeoutError:
        errors.append(f"Timed out after {timeout}s")
        return "timeout", warnings, errors
    except ValueError as exc:
        errors.append(f"Invalid URL: {exc}")
        return "invalid", warnings, errors


def check_url(url: str, timeout: int, offline: bool = False) -> LinkResult:
    result = LinkResult(url=url)
    result.errors.extend(legistar_format_errors(url))
    result.warnings.extend(legistar_meeting_link_warnings(url))

    if offline or should_skip_http(url):
        result.status = "format-only" if offline else "skipped"
        result.ok = not result.has_error
        if not offline and not url.startswith("#") and not urlparse(url).scheme:
            result.warnings.append("Relative or non-http URL (not fetched)")
        return result

    status, http_warnings, http_errors = http_check(url, timeout)
    result.status = status
    result.warnings.extend(http_warnings)
    result.errors.extend(http_errors)
    result.ok = not result.has_error
    return result


def print_detail(results: list[LinkResult]) -> None:
    for item in results:
        if item.status in ("skipped", "format-only") and not item.warnings and not item.errors:
            continue
        flag = "OK"
        if item.has_error:
            flag = "ERROR"
        elif item.has_warning:
            flag = "WARN"
        print(f"\n[{flag}] {item.url}")
        print(f"      Status: {item.status}")
        for msg in item.warnings:
            print(f"      Warning: {msg}")
        for msg in item.errors:
            print(f"      Error: {msg}")


def print_summary(results: list[LinkResult]) -> None:
    checked = [r for r in results if r.status not in ("skipped", "format-only")]
    passed = [r for r in checked if r.ok and not r.has_warning]
    warn = [r for r in results if r.has_warning and not r.has_error]
    err = [r for r in results if r.has_error]
    warnings_or_errors = len(warn) + len(err)

    rows = [
        ("Total URLs found", len(results)),
        ("HTTP checked", len(checked)),
        ("Passed (200 OK, no warnings)", len(passed)),
        ("Warnings / errors", warnings_or_errors),
    ]
    width = max(len(label) for label, _ in rows)
    print("\n" + "=" * (width + 18))
    print(f"{'Metric'.ljust(width)} | Count")
    print("-" * (width + 18))
    for label, count in rows:
        print(f"{label.ljust(width)} | {count}")
    print("=" * (width + 18))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pre-publish link checker for one file.")
    parser.add_argument(
        "path",
        type=Path,
        help="File to scan (e.g. content/brief-2.md or brief/2/index.html)",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=DEFAULT_TIMEOUT,
        help=f"HTTP timeout in seconds (default {DEFAULT_TIMEOUT})",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Check Legistar ID+GUID format only. Do not fetch URLs.",
    )
    parser.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="Only print the summary table",
    )
    args = parser.parse_args(argv)

    path: Path = args.path
    if not path.is_file():
        print(f"Error: not a file: {path}", file=sys.stderr)
        return 2

    text = path.read_text(encoding="utf-8")
    urls = extract_urls(text)
    if not urls:
        print(f"No URLs found in {path}")
        print_summary([])
        return 0

    print(f"Checking {len(urls)} URL(s) in {path} …")
    results: list[LinkResult] = []
    for url in urls:
        results.append(check_url(url, args.timeout, offline=args.offline))
        if not args.offline:
            time.sleep(0.15)

    if not args.quiet:
        print_detail(results)
    print_summary(results)

    if any(r.has_error for r in results):
        return 1
    if any(r.has_warning for r in results):
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
