#!/usr/bin/env python3
"""One place for how our scripts ask the City's Legistar hosts for pages and data.

Every script in scripts/ and tools/ that fetches from webapi.legistar.com,
sanjose.legistar.com or legistar.granicus.com opens URLs through `urlopen()` here
(the link checker, check_links.py, keeps its own User-Agent and counts 403 as
reachable), so the headers live
in one place (`USER_AGENT`, `headers()`).

When a host refuses us (HTTP 401 or 403; the CDN's "Access Denied" page is a 403):

1. wait `BLOCK_RETRY_DELAY` seconds, then ask once more with the same headers;
2. if it refuses again, stop the run with one plain line that names the host,
   the status and the headers sent, and points to docs/LEGISTAR-BLOCKED.md.

We never rotate through other browser identities to get past a block. After a
host has refused twice, later calls to it in the same run stop at once, without
asking again.

`CityBlocked` is a SystemExit, so a script stops even inside a loop that catches
ordinary errors. The exit status is 1 and the BLOCKED line is printed on stderr.
"""

from __future__ import annotations

import sys
import time
import urllib.error
import urllib.parse
import urllib.request

# The City's CDN answers HTTP 403 "Access Denied" to script User-Agents
# (Python-urllib and similar). This value has worked since Dec 12, 2026.
USER_AGENT = "Mozilla/5.0"
BLOCK_STATUSES = frozenset({401, 403})
BLOCK_RETRY_DELAY = 30  # seconds
RUNBOOK = "docs/LEGISTAR-BLOCKED.md"

# Hosts that refused twice in this run. Later calls to them stop at once.
_blocked_hosts: dict[str, str] = {}


def headers(accept: str | None = None) -> dict[str, str]:
    """The headers every City request sends."""
    out = {"User-Agent": USER_AGENT}
    if accept:
        out["Accept"] = accept
    return out


def describe_headers(sent: dict[str, str]) -> str:
    return "; ".join(f"{k}: {v}" for k, v in sent.items())


def block_line(url: str, status: int, sent: dict[str, str], retried: bool = True) -> str:
    host = urllib.parse.urlsplit(url).hostname or url
    when = f"twice, {BLOCK_RETRY_DELAY} s apart" if retried else "earlier in this run"
    reason = "Access Denied" if status == 403 else "Unauthorized" if status == 401 else "refused"
    return (
        f"BLOCKED: {host} answered HTTP {status} ({reason}) {when}, for {url}. "
        f"Headers sent: {describe_headers(sent)}. No more requests went to this host in this run. "
        f"What to do: {RUNBOOK}"
    )


class CityBlocked(SystemExit):
    """A City host refused us twice. Stops the script with the BLOCKED line."""

    def __init__(self, url: str, status: int, sent: dict[str, str], retried: bool = True):
        self.url = url
        self.status = status
        self.host = urllib.parse.urlsplit(url).hostname or url
        self.line = block_line(url, status, sent, retried)
        super().__init__(self.line)


def _looks_blocked(exc: urllib.error.HTTPError) -> bool:
    # The CDN's "Access Denied" page comes with HTTP 403. The body is not read
    # here, so callers can still read it for their own error messages.
    return exc.code in BLOCK_STATUSES


def _open(url: str, sent: dict[str, str], timeout: float, opener):
    req = urllib.request.Request(url, headers=sent)
    if opener is not None:
        return opener.open(req, timeout=timeout)
    return urllib.request.urlopen(req, timeout=timeout)


def urlopen(url: str, *, accept: str | None = None, timeout: float = 90, opener=None):
    """Open a City URL like urllib.request.urlopen, with the shared headers.

    Other HTTP errors (404, 500, redirects through a no-redirect opener) and
    network errors are raised as usual, so each caller keeps its own handling.
    A block (HTTP 401 or 403) gets one polite retry, then CityBlocked.
    """
    sent = headers(accept)
    host = urllib.parse.urlsplit(url).hostname or ""
    if host in _blocked_hosts:
        raise CityBlocked(url, int(_blocked_hosts[host]), sent, retried=False)
    for attempt in (1, 2):
        try:
            return _open(url, sent, timeout, opener)
        except urllib.error.HTTPError as exc:
            if not _looks_blocked(exc):
                raise
            if attempt == 1:
                print(
                    f"{host} answered HTTP {exc.code} for {url}; waiting {BLOCK_RETRY_DELAY} s "
                    "to ask once more with the same headers",
                    file=sys.stderr,
                )
                time.sleep(BLOCK_RETRY_DELAY)
                continue
            _blocked_hosts[host] = str(exc.code)
            raise CityBlocked(url, exc.code, sent) from exc
    raise AssertionError("unreachable")


def reset() -> None:
    """Forget hosts that refused (for tests)."""
    _blocked_hosts.clear()
