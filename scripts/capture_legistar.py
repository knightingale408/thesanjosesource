#!/usr/bin/env python3
"""Capture San José Legistar records with timestamps, keeping every version.

pull_legistar.py keeps only the newest copy of each meeting's JSON and turns it
into site pages. This script does a different job: it keeps the history. Each
run asks the public Legistar API for City Council meetings in a date window,
and every record that is new or changed since the last run is written down
with the time it was captured. Nothing is overwritten.

Two stores, same data:

- data/capture/ledger/YYYY-MM.ndjson  (committed; the master copy)
  Append-only. One line per new record version, plus one line per run.
  Each line carries a chain hash over the line before it, so a later edit to
  any line breaks every hash after it (`--verify` checks this).
- data/capture/legistar.sqlite        (not committed; rebuilt from the ledger)
  Tables runs, requests, entities, versions for queries. `--rebuild` makes it
  again from the ledger on a fresh machine.

Record kinds and their keys:
  event (EventId) · eventitem (EventItemId) · matter (MatterId)
  history (MatterHistoryId) · attachment (MatterAttachmentId) · vote (VoteId)
  document (URL; only with --hash-documents: SHA-256 and size of each PDF)

A record missing from a list that used to hold it (an item pulled from an
agenda, a replaced attachment) gets a "removed" version. It is not deleted.

This script only reads Legistar and writes under data/capture/. It does not
change content/, pages, or anything that publishes (data/ is excluded from
the publish file list). Standard library only.

Examples:
  python3 scripts/capture_legistar.py                    # 30 days back, 30 ahead
  python3 scripts/capture_legistar.py --since 2026-11-17 --until 2026-12-08
  python3 scripts/capture_legistar.py --hash-documents   # also hash PDFs
  python3 scripts/capture_legistar.py --stats            # counts, as JSON
  python3 scripts/capture_legistar.py --changes --after 2026-12-01
  python3 scripts/capture_legistar.py --verify
  python3 scripts/capture_legistar.py --rebuild
"""

from __future__ import annotations

import argparse
import email.utils
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Iterable

sys.path.insert(0, str(Path(__file__).resolve().parent))
import city_http  # noqa: E402  (shared City headers and block handling)

CLIENT = "sanjose"
API_BASE = f"https://webapi.legistar.com/v1/{CLIENT}"
ACCEPT = "application/json, */*"

# Run states. Only HEALTHY ones count as a check of the record; "ok" is the
# label runs used before Dec 12, 2026 and stays healthy so old ledger lines read
# the same. The exit code tells the workflow what happened (it turns the
# Actions run red for anything that is not 0).
#   success    every call worked and at least one new version was stored
#   no_change  every call worked and nothing new was stored
#   partial    the meeting list came back, but some other API calls failed
#   blocked    a Legistar host refused us (HTTP 401/403) on any call, even after
#              city_http's one polite retry. Never reported as a success.
#   failed     no meeting list came back for any other reason, or the run crashed
HEALTHY_STATUSES = frozenset({"success", "no_change", "ok"})
EXIT_CODES = {"success": 0, "no_change": 0, "partial": 2, "failed": 3, "blocked": 4}
ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DIR = ROOT / "data" / "capture"
SCHEMA_VERSION = 1
GENESIS = "0" * 64

# kind -> (id field, parent field or None)
KINDS: dict[str, tuple[str, str | None]] = {
    "event": ("EventId", None),
    "eventitem": ("EventItemId", "EventItemEventId"),
    "matter": ("MatterId", None),
    "history": ("MatterHistoryId", "MatterHistoryMatterId"),
    "attachment": ("MatterAttachmentId", None),  # parent set from the request
    "vote": ("VoteId", "VoteEventItemId"),
    "document": ("url", None),
}


# ---------------------------------------------------------------- helpers


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def canonical(obj: object) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def git_sha() -> str:
    # The workflow runs main's code inside a checkout of the data branch, so
    # HEAD there is the data commit. It passes the code's commit explicitly.
    code_sha = os.environ.get("CAPTURE_CODE_SHA", "").strip()
    if code_sha:
        return code_sha[:7]
    try:
        out = subprocess.run(
            ["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True, timeout=10,
        )
        return out.stdout.strip()
    except Exception:  # noqa: BLE001
        return ""


@dataclass
class Response:
    status: int
    body: bytes
    server_date: str = ""  # HTTP Date header, as ISO UTC
    content_type: str = ""
    elapsed_ms: int = 0
    error: str = ""


Fetcher = Callable[[str], Response]


def http_fetch(url: str, *, attempts: int = 4, timeout: int = 90, pause: float = 0.2) -> Response:
    """GET with retries on 429, 5xx and network errors. Never raises.

    Headers and the one polite retry on a block come from city_http. A block
    comes back as its 401/403 status and is not retried again here."""
    last = Response(status=0, body=b"", error="not attempted")
    for attempt in range(attempts):
        if attempt:
            time.sleep(2 ** attempt)
        started = time.monotonic()
        try:
            with city_http.urlopen(url, accept=ACCEPT, timeout=timeout) as resp:
                body = resp.read()
                last = Response(
                    status=resp.status,
                    body=body,
                    server_date=_http_date(resp.headers.get("Date")),
                    content_type=resp.headers.get("Content-Type", ""),
                    elapsed_ms=int((time.monotonic() - started) * 1000),
                )
                time.sleep(pause)
                return last
        except city_http.CityBlocked as exc:
            return Response(status=exc.status, body=b"", error=f"HTTP {exc.status} blocked",
                            elapsed_ms=int((time.monotonic() - started) * 1000))
        except urllib.error.HTTPError as exc:
            last = Response(
                status=exc.code,
                body=b"",
                server_date=_http_date(exc.headers.get("Date") if exc.headers else None),
                elapsed_ms=int((time.monotonic() - started) * 1000),
                error=f"HTTP {exc.code}",
            )
            if exc.code != 429 and exc.code < 500:
                return last
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = Response(status=0, body=b"", error=f"network: {exc}",
                            elapsed_ms=int((time.monotonic() - started) * 1000))
    return last


def _http_date(value: str | None) -> str:
    if not value:
        return ""
    try:
        parsed = email.utils.parsedate_to_datetime(value)
        return parsed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    except (TypeError, ValueError):
        return ""


def api_url(path: str, params: dict | None = None) -> str:
    url = API_BASE + path
    if params:
        url += "?" + urllib.parse.urlencode(params, safe="$,()'")
    return url


# ---------------------------------------------------------------- storage

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS runs (
  run_id TEXT PRIMARY KEY, started_at TEXT, finished_at TEXT, status TEXT,
  args TEXT, git_sha TEXT, requests INTEGER, failed_requests INTEGER,
  new_versions INTEGER, chain_head TEXT, error TEXT
);
CREATE TABLE IF NOT EXISTS requests (
  id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT, captured_at TEXT,
  server_date TEXT, url TEXT, status INTEGER, sha256 TEXT, bytes INTEGER,
  elapsed_ms INTEGER, error TEXT
);
CREATE TABLE IF NOT EXISTS entities (
  kind TEXT, key TEXT, parent TEXT, first_seen TEXT, last_seen TEXT,
  current_sha TEXT, versions INTEGER, removed INTEGER DEFAULT 0,
  PRIMARY KEY (kind, key)
);
CREATE TABLE IF NOT EXISTS versions (
  kind TEXT, key TEXT, seq INTEGER, captured_at TEXT, server_date TEXT,
  run_id TEXT, sha256 TEXT, chain TEXT, record TEXT,
  PRIMARY KEY (kind, key, seq)
);
CREATE INDEX IF NOT EXISTS versions_time ON versions (captured_at);
CREATE INDEX IF NOT EXISTS entities_parent ON entities (kind, parent);
"""


class Store:
    """SQLite index plus the append-only NDJSON ledger."""

    def __init__(self, base: Path):
        self.base = base
        self.ledger_dir = base / "ledger"
        self.ledger_dir.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(base / "legistar.sqlite")
        self.db.executescript(SCHEMA)
        self.db.execute("INSERT OR IGNORE INTO meta VALUES ('schema_version', ?)", (str(SCHEMA_VERSION),))
        self.chain = self._ledger_head()
        self.db.commit()

    # ledger -----------------------------------------------------------

    def ledger_files(self) -> list[Path]:
        return sorted(self.ledger_dir.glob("*.ndjson"))

    def iter_ledger(self) -> Iterable[dict]:
        for path in self.ledger_files():
            with path.open(encoding="utf-8") as fh:
                for n, line in enumerate(fh, 1):
                    line = line.strip()
                    if line:
                        try:
                            yield json.loads(line)
                        except json.JSONDecodeError as exc:
                            raise SystemExit(f"{path.name} line {n}: not JSON ({exc})") from exc

    def _ledger_head(self) -> str:
        head = GENESIS
        files = self.ledger_files()
        if not files:
            return head
        last_line = ""
        with files[-1].open(encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    last_line = line
        if last_line:
            head = json.loads(last_line)["chain"]
        return head

    def append(self, entry: dict) -> dict:
        """Add prev + chain to an entry and append it to this month's file."""
        entry = dict(entry)
        entry["prev"] = self.chain
        entry["chain"] = sha256_text(self.chain + canonical({k: v for k, v in entry.items() if k != "chain"}))
        self.chain = entry["chain"]
        month = entry["captured_at"][:7]
        with (self.ledger_dir / f"{month}.ndjson").open("a", encoding="utf-8") as fh:
            fh.write(canonical(entry) + "\n")
        return entry

    # entities ---------------------------------------------------------

    def current(self, kind: str, key: str) -> tuple[str, int, int] | None:
        row = self.db.execute(
            "SELECT current_sha, versions, removed FROM entities WHERE kind=? AND key=?", (kind, key)
        ).fetchone()
        return row if row else None

    def live_children(self, kind: str, parent: str) -> set[str]:
        rows = self.db.execute(
            "SELECT key FROM entities WHERE kind=? AND parent=? AND removed=0", (kind, parent)
        ).fetchall()
        return {r[0] for r in rows}

    def index_version(self, entry: dict) -> None:
        kind, key = entry["kind"], entry["key"]
        record = entry.get("record")
        removed = 1 if entry.get("removed") else 0
        prior = self.current(kind, key)
        seq = (prior[1] if prior else 0) + 1
        self.db.execute(
            "INSERT OR REPLACE INTO versions VALUES (?,?,?,?,?,?,?,?,?)",
            (kind, key, seq, entry["captured_at"], entry.get("server_date", ""), entry["run_id"],
             entry["sha256"], entry["chain"], canonical(record) if record is not None else None),
        )
        if prior:
            self.db.execute(
                "UPDATE entities SET current_sha=?, versions=?, last_seen=?, removed=?, "
                "parent=COALESCE(?, parent) WHERE kind=? AND key=?",
                (entry["sha256"], seq, entry["captured_at"], removed, entry.get("parent"), kind, key),
            )
        else:
            self.db.execute(
                "INSERT INTO entities VALUES (?,?,?,?,?,?,?,?)",
                (kind, key, entry.get("parent"), entry["captured_at"], entry["captured_at"],
                 entry["sha256"], seq, removed),
            )

    def touch(self, kind: str, key: str, when: str) -> None:
        self.db.execute("UPDATE entities SET last_seen=? WHERE kind=? AND key=?", (when, kind, key))


# ---------------------------------------------------------------- capture


@dataclass
class Run:
    store: Store
    fetch: Fetcher
    args: dict
    run_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    started_at: str = field(default_factory=utc_now)
    requests: int = 0
    failed: int = 0
    new_versions: int = 0
    failures: list[str] = field(default_factory=list)
    listings_tried: int = 0   # /events calls (one per body)
    listings_ok: int = 0
    listing_statuses: list[int] = field(default_factory=list)
    refused: list[tuple[int, str]] = field(default_factory=list)  # (status, url) for 401/403

    # one HTTP call, logged
    def get(self, url: str) -> tuple[Response, str]:
        resp = self.fetch(url)
        captured_at = utc_now()
        self.requests += 1
        digest = hashlib.sha256(resp.body).hexdigest() if resp.body else ""
        if resp.error or resp.status != 200:
            self.failed += 1
            self.failures.append(f"{resp.error or resp.status} {url}")
        if resp.status in city_http.BLOCK_STATUSES:
            self.refused.append((resp.status, url))
        self.store.db.execute(
            "INSERT INTO requests (run_id, captured_at, server_date, url, status, sha256, bytes, elapsed_ms, error)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (self.run_id, captured_at, resp.server_date, url, resp.status, digest, len(resp.body),
             resp.elapsed_ms, resp.error),
        )
        return resp, captured_at

    def get_json(self, path: str, params: dict | None = None) -> tuple[object | None, Response, str]:
        url = api_url(path, params)
        resp, at = self.get(url)
        if resp.status != 200 or not resp.body:
            return None, resp, at
        try:
            return json.loads(resp.body), resp, at
        except json.JSONDecodeError:
            self.failed += 1
            self.failures.append(f"bad JSON {url}")
            return None, resp, at

    # record one observed version
    def observe(self, kind: str, record: dict, *, at: str, resp: Response, parent: str | None = None,
                source: str = "") -> None:
        id_field, parent_field = KINDS[kind]
        key = str(record.get(id_field, "")).strip()
        if not key:
            return
        if parent is None and parent_field:
            value = record.get(parent_field)
            parent = str(value) if value not in (None, "") else None
        digest = sha256_text(canonical(record))
        prior = self.store.current(kind, key)
        if prior and prior[0] == digest and not prior[2]:
            self.store.touch(kind, key, at)
            return
        entry = self.store.append({
            "t": "version", "kind": kind, "key": key, "parent": parent,
            "captured_at": at, "server_date": resp.server_date, "run_id": self.run_id,
            "source": source, "sha256": digest, "record": record,
        })
        self.store.index_version(entry)
        self.new_versions += 1

    def observe_list(self, kind: str, rows: list, *, at: str, resp: Response, parent: str, source: str) -> None:
        """Observe a full child list and mark children that dropped off it as removed."""
        id_field, _ = KINDS[kind]
        seen: set[str] = set()
        for row in rows:
            if isinstance(row, dict):
                self.observe(kind, row, at=at, resp=resp, parent=parent, source=source)
                key = str(row.get(id_field, "")).strip()
                if key:
                    seen.add(key)
        for gone in sorted(self.store.live_children(kind, parent) - seen):
            entry = self.store.append({
                "t": "version", "kind": kind, "key": gone, "parent": parent,
                "captured_at": at, "server_date": resp.server_date, "run_id": self.run_id,
                "source": source, "sha256": sha256_text("removed"), "removed": True, "record": None,
            })
            self.store.index_version(entry)
            self.new_versions += 1

    # documents: hash each PDF once per URL unless asked to re-hash
    def hash_document(self, url: str, *, rehash: bool) -> None:
        url = (url or "").strip()
        if not url.startswith("http"):
            return
        if not rehash and self.store.current("document", url):
            return
        resp, at = self.get(url)
        if resp.status != 200 or not resp.body:
            return  # failure is in the requests table; no version without bytes
        self.observe("document", {
            "url": url,
            "sha256": hashlib.sha256(resp.body).hexdigest(),
            "bytes": len(resp.body),
            "content_type": resp.content_type,
        }, at=at, resp=resp, source="document")

    # the run ------------------------------------------------------------

    def capture(self, bodies: list[str], since: date, until: date, *, hash_documents: bool,
                rehash: bool) -> None:
        for body in bodies:
            escaped = body.replace("'", "''")
            filt = (f"EventBodyName eq '{escaped}' and EventDate ge datetime'{since.isoformat()}' "
                    f"and EventDate le datetime'{until.isoformat()}'")
            events, resp, at = self.get_json("/events", {"$filter": filt, "$orderby": "EventDate asc"})
            self.listings_tried += 1
            if not isinstance(events, list):
                self.listing_statuses.append(resp.status)
                continue
            self.listings_ok += 1
            for event in events:
                if not isinstance(event, dict) or not event.get("EventId"):
                    continue
                self.capture_event(event, at=at, resp=resp, hash_documents=hash_documents, rehash=rehash)
                self.store.db.commit()  # keep partial progress if a later event fails

    def capture_event(self, event: dict, *, at: str, resp: Response, hash_documents: bool, rehash: bool) -> None:
        event_id = str(event["EventId"])
        print(f"event {event_id} {str(event.get('EventDate', ''))[:10]} {event.get('EventBodyName')}",
              file=sys.stderr)
        self.observe("event", event, at=at, resp=resp, source="/events")
        if hash_documents:
            for f in ("EventAgendaFile", "EventMinutesFile"):
                self.hash_document(str(event.get(f) or ""), rehash=rehash)

        items, iresp, iat = self.get_json(f"/events/{event_id}/eventitems")
        if not isinstance(items, list):
            return
        self.observe_list("eventitem", items, at=iat, resp=iresp, parent=event_id,
                          source=f"/events/{event_id}/eventitems")

        matter_ids: list[str] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            mid = item.get("EventItemMatterId")
            if mid and str(mid) not in matter_ids:
                matter_ids.append(str(mid))
            eid = item.get("EventItemId")
            if mid and eid:
                votes, vresp, vat = self.get_json(f"/eventitems/{eid}/votes")
                if isinstance(votes, list):
                    self.observe_list("vote", votes, at=vat, resp=vresp, parent=str(eid),
                                      source=f"/eventitems/{eid}/votes")

        for mid in matter_ids:
            matter, mresp, mat = self.get_json(f"/matters/{mid}")
            if isinstance(matter, dict):
                self.observe("matter", matter, at=mat, resp=mresp, source=f"/matters/{mid}")
            hist, hresp, hat = self.get_json(f"/matters/{mid}/histories")
            if isinstance(hist, list):
                self.observe_list("history", hist, at=hat, resp=hresp, parent=mid,
                                  source=f"/matters/{mid}/histories")
            atts, aresp, aat = self.get_json(f"/matters/{mid}/attachments")
            if isinstance(atts, list):
                self.observe_list("attachment", atts, at=aat, resp=aresp, parent=mid,
                                  source=f"/matters/{mid}/attachments")
                if hash_documents:
                    for att in atts:
                        if isinstance(att, dict):
                            self.hash_document(str(att.get("MatterAttachmentHyperlink") or ""), rehash=rehash)

    def finish(self, status: str, error: str = "") -> dict:
        finished = utc_now()
        summary = self.store.append({
            "t": "run", "run_id": self.run_id, "captured_at": finished, "started_at": self.started_at,
            "status": status, "args": self.args, "git_sha": git_sha(), "requests": self.requests,
            "failed_requests": self.failed, "new_versions": self.new_versions, "error": error,
            "schema": SCHEMA_VERSION,
        })
        self.store.db.execute(
            "INSERT OR REPLACE INTO runs VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (self.run_id, self.started_at, finished, status, canonical(self.args), summary["git_sha"],
             self.requests, self.failed, self.new_versions, summary["chain"], error),
        )
        self.store.db.commit()
        return summary


# ---------------------------------------------------------------- reports


def verify(store: Store) -> tuple[bool, str]:
    prev = GENESIS
    count = 0
    for entry in store.iter_ledger():
        count += 1
        if entry.get("prev") != prev:
            return False, f"line {count}: prev hash does not match the line before"
        body = {k: v for k, v in entry.items() if k != "chain"}
        if sha256_text(prev + canonical(body)) != entry.get("chain"):
            return False, f"line {count}: chain hash does not match its contents"
        if entry.get("t") == "version" and not entry.get("removed"):
            if sha256_text(canonical(entry.get("record"))) != entry.get("sha256"):
                return False, f"line {count}: record hash does not match the record"
        prev = entry["chain"]
    return True, f"{count} ledger lines verified; head {prev}"


def rebuild(base: Path) -> str:
    db_path = base / "legistar.sqlite"
    if db_path.exists():
        db_path.unlink()
    store = Store(base)
    for entry in store.iter_ledger():
        if entry.get("t") == "version":
            store.index_version(entry)
        elif entry.get("t") == "run":
            store.db.execute(
                "INSERT OR REPLACE INTO runs VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (entry["run_id"], entry.get("started_at"), entry["captured_at"], entry.get("status"),
                 canonical(entry.get("args")), entry.get("git_sha"), entry.get("requests"),
                 entry.get("failed_requests"), entry.get("new_versions"), entry["chain"], entry.get("error")),
            )
            # a run that saw an entity unchanged is not in the ledger; last_seen
            # after a rebuild is therefore the last version time, not the last run.
    store.db.commit()
    return f"rebuilt {db_path.relative_to(ROOT) if db_path.is_relative_to(ROOT) else db_path}"


def stats(store: Store) -> dict:
    db = store.db
    one = lambda sql, *a: db.execute(sql, a).fetchone()[0]  # noqa: E731
    kinds = {k: {"records": n, "versions": v, "changed": c, "removed": r}
             for k, n, v, c, r in db.execute(
                 "SELECT kind, COUNT(*), SUM(versions), SUM(versions>1), SUM(removed) FROM entities GROUP BY kind")}
    first = one("SELECT MIN(captured_at) FROM versions")
    last = one("SELECT MAX(finished_at) FROM runs")
    days = 0
    if first and last:
        days = (datetime.fromisoformat(last.replace("Z", "+00:00"))
                - datetime.fromisoformat(first.replace("Z", "+00:00"))).days
    meetings = db.execute(
        "SELECT MIN(json_extract(record,'$.EventDate')), MAX(json_extract(record,'$.EventDate')) "
        "FROM versions WHERE kind='event' AND record IS NOT NULL").fetchone()
    return {
        "as_of": utc_now(),
        "capture_first": first, "capture_last_run": last, "capture_span_days": days,
        "runs": one("SELECT COUNT(*) FROM runs"),
        "runs_ok": one("SELECT COUNT(*) FROM runs WHERE status IN ('ok','success','no_change')"),
        "meeting_dates": {"earliest": (meetings[0] or "")[:10], "latest": (meetings[1] or "")[:10]},
        "kinds": kinds,
        "total_records": one("SELECT COUNT(*) FROM entities"),
        "total_versions": one("SELECT COUNT(*) FROM versions"),
        "records_with_later_changes": one("SELECT COUNT(*) FROM entities WHERE versions>1"),
        "ledger_lines": sum(1 for _ in store.iter_ledger()),
        "ledger_bytes": sum(p.stat().st_size for p in store.ledger_files()),
        "chain_head": store.chain,
    }


def changes(store: Store, after: str) -> list[dict]:
    """Every version after the first one, captured at or after `after`, with field diffs."""
    out = []
    rows = store.db.execute(
        "SELECT kind, key, seq, captured_at, record FROM versions WHERE seq>1 AND captured_at>=? "
        "ORDER BY captured_at", (after,)).fetchall()
    for kind, key, seq, at, record in rows:
        prev = store.db.execute(
            "SELECT record FROM versions WHERE kind=? AND key=? AND seq=?", (kind, key, seq - 1)).fetchone()
        old = json.loads(prev[0]) if prev and prev[0] else {}
        new = json.loads(record) if record else {}
        if not new:
            diff = {"_removed": True}
        else:
            diff = {k: {"from": old.get(k), "to": new.get(k)}
                    for k in sorted(set(old) | set(new)) if old.get(k) != new.get(k)}
        out.append({"kind": kind, "key": key, "version": seq, "captured_at": at, "changed": diff})
    return out


def classify(run: "Run") -> str:
    """Name what a finished run did. See HEALTHY_STATUSES for the states."""
    if run.refused:
        return "blocked"
    if run.listings_tried and not run.listings_ok:
        refused = any(code in (401, 403) for code in run.listing_statuses)
        return "blocked" if refused else "failed"
    api_failures = [f for f in run.failures if "webapi.legistar.com" in f]
    if api_failures:
        return "partial"
    return "success" if run.new_versions else "no_change"


def run_status(store: "Store") -> dict:
    """Latest run, last healthy run and the failure streak, read from the ledger."""
    runs = [e for e in store.iter_ledger() if e.get("t") == "run"]
    runs.sort(key=lambda e: str(e.get("captured_at", "")))

    def brief(e: dict | None) -> dict | None:
        if not e:
            return None
        return {"run_id": e.get("run_id"), "status": e.get("status"), "captured_at": e.get("captured_at"),
                "requests": e.get("requests"), "failed_requests": e.get("failed_requests"),
                "new_versions": e.get("new_versions"), "error": str(e.get("error") or "")[:500]}

    streak = 0
    for e in reversed(runs):
        if e.get("status") in HEALTHY_STATUSES:
            break
        streak += 1
    healthy = next((e for e in reversed(runs) if e.get("status") in HEALTHY_STATUSES), None)
    latest = runs[-1] if runs else None
    return {
        "as_of": utc_now(),
        "state": latest.get("status") if latest else "none",
        "healthy": bool(latest) and latest.get("status") in HEALTHY_STATUSES,
        "failure_streak": streak,
        "latest_run": brief(latest),
        "last_healthy_run": brief(healthy),
        "runs_total": len(runs),
    }


# ---------------------------------------------------------------- CLI


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--since", help="first meeting date, YYYY-MM-DD (default: 30 days ago)")
    p.add_argument("--until", help="last meeting date, YYYY-MM-DD (default: 30 days ahead)")
    p.add_argument("--body", action="append", dest="bodies",
                   help='Legistar body name, exact match (default "City Council"; repeatable)')
    p.add_argument("--dir", default=str(DEFAULT_DIR), help="capture folder (default data/capture)")
    p.add_argument("--hash-documents", action="store_true", help="download and hash agenda, minutes and attachment PDFs")
    p.add_argument("--rehash", action="store_true", help="with --hash-documents: hash every PDF again")
    p.add_argument("--stats", action="store_true", help="print counts as JSON and stop")
    p.add_argument("--changes", action="store_true", help="print later versions with field changes and stop")
    p.add_argument("--after", default="", help="with --changes: capture time lower bound (YYYY-MM-DD)")
    p.add_argument("--verify", action="store_true", help="check every ledger hash and stop")
    p.add_argument("--status", action="store_true",
                   help="print the latest run state, last healthy run and failure streak as JSON and stop")
    p.add_argument("--rebuild", action="store_true", help="remake the SQLite file from the ledger and stop")
    return p.parse_args(argv)


def main(argv: list[str] | None = None, fetch: Fetcher = http_fetch) -> int:
    args = parse_args(argv)
    base = Path(args.dir)
    base.mkdir(parents=True, exist_ok=True)

    if args.rebuild:
        print(rebuild(base))
        return 0
    store = Store(base)
    # A fresh machine has the ledger (from git) but no database, or an old one.
    # Rebuild first, or every record would look new and be written twice.
    ledger_versions = sum(1 for e in store.iter_ledger() if e.get("t") == "version")
    db_versions = store.db.execute("SELECT COUNT(*) FROM versions").fetchone()[0]
    if ledger_versions != db_versions:
        store.db.close()
        print(f"database out of step with ledger ({db_versions} vs {ledger_versions}); " + rebuild(base),
              file=sys.stderr)
        store = Store(base)
    if args.verify:
        ok, msg = verify(store)
        print(("OK: " if ok else "FAILED: ") + msg)
        return 0 if ok else 1
    if args.stats:
        print(json.dumps(stats(store), indent=2))
        return 0
    if args.status:
        print(json.dumps(run_status(store), indent=2))
        return 0
    if args.changes:
        print(json.dumps(changes(store, args.after), indent=2, ensure_ascii=False))
        return 0

    today = datetime.now(timezone.utc).astimezone().date()
    try:
        since = date.fromisoformat(args.since) if args.since else today - timedelta(days=30)
        until = date.fromisoformat(args.until) if args.until else today + timedelta(days=30)
    except ValueError as exc:
        raise SystemExit(f"Bad date: {exc} (use YYYY-MM-DD)") from exc
    if until < since:
        raise SystemExit("--until is before --since")
    bodies = args.bodies or ["City Council"]

    run = Run(store, fetch, {"since": since.isoformat(), "until": until.isoformat(), "bodies": bodies,
                             "hash_documents": args.hash_documents})
    try:
        run.capture(bodies, since, until, hash_documents=args.hash_documents, rehash=args.rehash)
    except KeyboardInterrupt:
        run.finish("interrupted")
        return 130
    except Exception as exc:  # noqa: BLE001  record the failure, keep what was captured
        run.finish("failed", error=repr(exc))
        raise
    status = classify(run)
    error = "; ".join(run.failures[:20])
    block = ""
    if status == "blocked":
        code, url = run.refused[0]
        block = city_http.block_line(url, code, city_http.headers(ACCEPT))
        error = f"{block} | {error}"
    summary = run.finish(status, error=error)
    print(json.dumps({k: summary[k] for k in ("run_id", "status", "requests", "failed_requests",
                                               "new_versions", "chain")}, indent=2))
    if block:
        print(block, file=sys.stderr)
    if status not in HEALTHY_STATUSES:
        print(f"capture {status}: {summary['error'][:500]}", file=sys.stderr)
    return EXIT_CODES[status]


if __name__ == "__main__":
    sys.exit(main())
