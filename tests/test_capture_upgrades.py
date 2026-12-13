"""Tests for capture outage failure, offline ledger link check, and Record Watch."""

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def _load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


cap = _load("capture_legistar_upg", "scripts/capture_legistar.py")
ledger_links = _load("check_ledger_links", "scripts/check_ledger_links.py")
record_watch = _load("record_watch", "scripts/record_watch.py")


def test_total_api_outage_returns_exit_code_4_and_blocked_status(tmp_path: Path):
    def blocked(_url: str):
        return cap.Response(status=403, body=b"", error="HTTP 403")

    rc = cap.main(
        ["--dir", str(tmp_path), "--since", "2026-12-01", "--until", "2026-12-31"],
        fetch=blocked,
    )
    assert rc == 4
    store = cap.Store(tmp_path)
    status, reqs, failed = store.db.execute(
        "SELECT status, requests, failed_requests FROM runs"
    ).fetchone()
    assert status == "blocked"
    assert reqs > 0 and failed == reqs


def test_check_ledger_links_passes_on_real_repo():
    errors, warnings, stats = ledger_links.check_repo(ROOT)
    assert errors == [], errors
    assert stats["legistar_urls_checked"] > 100
    assert stats["meetings_in_ledger"] == stats["meetings_total"]
    assert stats["items_in_ledger"] >= 50


def test_check_ledger_links_catches_api_id_and_guid_mismatch(tmp_path: Path):
    (tmp_path / "data" / "capture" / "ledger").mkdir(parents=True)
    ledger_line = {
        "t": "version",
        "kind": "matter",
        "key": "15915",
        "record": {"MatterId": 15915, "MatterFile": "26-1183"},
    }
    (tmp_path / "data" / "capture" / "ledger" / "2026-12.ndjson").write_text(
        json.dumps(ledger_line) + "\n", encoding="utf-8"
    )
    (tmp_path / "page1.html").write_text(
        '<a href="https://sanjose.legistar.com/LegislationDetail.aspx?ID=15915&GUID=11111111-1111-1111-1111-111111111111">Bad API ID</a>\n'
        '<a href="https://sanjose.legistar.com/LegislationDetail.aspx?ID=8307101&GUID=11111111-1111-1111-1111-111111111111">Item</a>',
        encoding="utf-8",
    )
    (tmp_path / "page2.html").write_text(
        '<a href="https://sanjose.legistar.com/LegislationDetail.aspx?ID=8307101&GUID=22222222-2222-2222-2222-222222222222">Mismatch</a>',
        encoding="utf-8",
    )
    errors, _warnings, _stats = ledger_links.check_repo(tmp_path)
    assert any("API MatterId=15915" in e for e in errors), errors
    assert any("GUID mismatch" in e for e in errors), errors


def test_record_watch_reports_new_amended_and_removed(tmp_path: Path):
    event = {"EventId": 1, "EventDate": "2026-12-08T00:00:00", "EventBodyName": "City Council", "EventMinutesFile": None}
    items = [
        {"EventItemId": 10, "EventItemEventId": 1, "EventItemMatterId": 100, "EventItemMatterFile": "26-1279", "EventItemTitle": "Clear Channel"},
        {"EventItemId": 11, "EventItemEventId": 1, "EventItemMatterId": 101, "EventItemMatterFile": "26-1280", "EventItemTitle": "Data Centers"},
    ]

    def fake(url: str):
        path = url.replace(cap.API_BASE, "").split("?")[0]
        if path == "/events":
            body = [event]
        elif path == "/events/1/eventitems":
            body = items
        elif path.endswith("/votes") or path.endswith("/histories") or path.endswith("/attachments"):
            body = []
        elif path.startswith("/matters/"):
            body = {"MatterId": int(path.split("/")[2]), "MatterStatusName": "Agenda Ready"}
        else:
            return cap.Response(status=404, body=b"", error="HTTP 404")
        return cap.Response(status=200, body=json.dumps(body).encode(), server_date="2026-12-07T12:00:00Z")

    assert cap.main(["--dir", str(tmp_path), "--since", "2026-12-01", "--until", "2026-12-31"], fetch=fake) == 0
    # Second run: minutes posted & item 11 withdrawn
    event["EventMinutesFile"] = "https://sanjose.legistar.com/View.ashx?M=M&ID=1&GUID=11111111-1111-1111-1111-111111111111"
    items.pop()
    assert cap.main(["--dir", str(tmp_path), "--since", "2026-12-01", "--until", "2026-12-31"], fetch=fake) == 0

    md, counts = record_watch.build_report(tmp_path, after="2026-01-01", report_date="2026-12-08")
    assert counts["new_total"] == 5
    assert counts["amended_total"] == 1
    assert counts["removed_total"] == 1
    assert "EventMinutesFile" in md
    assert "eventitem `11`" in md
