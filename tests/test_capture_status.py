"""Tests for scripts/capture_status.py and the item-page capture block."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import capture_status  # noqa: E402
import render_records  # noqa: E402


def version(at, kind, key, record, parent=None):
    return json.dumps({"t": "version", "captured_at": at, "kind": kind, "key": key,
                       "parent": parent, "record": record})


def run(at, since, until, status="ok"):
    return json.dumps({"t": "run", "captured_at": at, "status": status,
                       "args": {"since": since, "until": until}})


def test_housekeeping_only_is_not_a_change():
    before = {"MatterTitle": "A", "MatterRowVersion": "x", "MatterLastModifiedUtc": "1"}
    after = {"MatterTitle": "A", "MatterRowVersion": "y", "MatterLastModifiedUtc": "2"}
    assert capture_status.describe_change("matter", before, after) == set()


def test_summary_reports_added_attachment_and_rename():
    lines = [
        version("2026-12-01T12:00:00Z", "matter", "1", {"MatterFile": "26-1", "MatterTitle": "T"}),
        version("2026-12-01T12:00:01Z", "attachment", "a", {"MatterAttachmentName": "Memorandum"}, "1"),
        version("2026-12-03T15:00:00Z", "attachment", "a", {"MatterAttachmentName": "Memo"}, "1"),
        version("2026-12-03T15:00:01Z", "attachment", "b", {"MatterAttachmentName": "Memorandum, rev."}, "1"),
        run("2026-12-04T10:00:00Z", "2026-11-01", "2026-12-31"),
        run("2026-12-05T10:00:00Z", "2026-11-01", "2026-12-31", status="partial"),
    ]
    out = capture_status.summarize(lines, {"26-1": "2026-12-01"})["26-1"]
    assert out["first_captured"] == "2026-12-01"
    assert out["last_checked"] == "2026-12-04"  # partial runs don't count
    assert out["changes"] == [{
        "date": "2026-12-03",
        "what": ["attachment added: “Memorandum, rev.”",
                 "attachment renamed: “Memorandum” to “Memo”"],
    }]


def test_capture_block_renders_and_passes_lint():
    status = {"first_captured": "2026-12-01", "last_checked": "2026-12-05", "changes": []}
    html = render_records.capture_html(status)
    assert "First saved." in html and "December 1, 2026" in html
    assert "None seen." in html
    assert render_records.capture_html(None) == ""


def test_only_healthy_runs_count_as_checks():
    lines = [
        version("2026-12-01T12:00:00Z", "matter", "1", {"MatterFile": "26-1", "MatterTitle": "T"}),
        run("2026-12-02T10:00:00Z", "2026-11-01", "2026-12-31", status="success"),
        run("2026-12-03T10:00:00Z", "2026-11-01", "2026-12-31", status="ok"),
        run("2026-12-04T10:00:00Z", "2026-11-01", "2026-12-31", status="no_change"),
        run("2026-12-05T10:00:00Z", "2026-11-01", "2026-12-31", status="blocked"),
        run("2026-12-06T10:00:00Z", "2026-11-01", "2026-12-31", status="failed"),
        run("2026-12-07T10:00:00Z", "2026-11-01", "2026-12-31", status="partial"),
    ]
    out = capture_status.summarize(lines, {"26-1": "2026-12-01"})["26-1"]
    assert out["last_checked"] == "2026-12-04"
