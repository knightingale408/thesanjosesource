"""Tests for automatic meeting-date status banners and GAP-03 item memo linking."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import build

ROOT = Path(__file__).resolve().parent.parent


def _sample_brief(meeting_date: str = "", meeting_url: str = "") -> build.Brief:
    return build.Brief(
        number=99,
        path=ROOT / "content" / "brief-99.md",
        title="Sample council brief",
        description="Sample description",
        date=datetime(2026, 12, 7),
        body_md="## Summary\n\nBody text.",
        meeting_date=meeting_date,
        meeting_url=meeting_url,
    )


def test_render_meeting_status_omitted_when_empty() -> None:
    brief = _sample_brief()
    assert build.render_meeting_status(brief) == ""


def test_render_meeting_status_with_date_and_url() -> None:
    url = "https://sanjose.legistar.com/MeetingDetail.aspx?ID=1427106&GUID=A02918C1-4B7D-4B88-9F21-582D80561D48"
    brief = _sample_brief(meeting_date="2026-12-15", meeting_url=url)
    html_out = build.render_meeting_status(brief)
    assert 'data-meeting-date="2026-12-15"' in html_out
    assert 'data-meeting-label="Dec. 15, 2026"' in html_out
    assert 'data-meeting-url="https://sanjose.legistar.com/MeetingDetail.aspx?ID=1427106&amp;GUID=A02918C1-4B7D-4B88-9F21-582D80561D48"' in html_out
    assert "Upcoming" in html_out
    assert "official meeting page" in html_out


def test_render_meeting_status_without_url() -> None:
    brief = _sample_brief(meeting_date="2027-01-12")
    html_out = build.render_meeting_status(brief)
    assert 'data-meeting-date="2027-01-12"' in html_out
    assert 'data-meeting-label="Jan. 12, 2027"' in html_out
    assert "data-meeting-url=" not in html_out


def test_brief_7_renders_meeting_status_banner() -> None:
    brief7 = build.load_brief(ROOT / "content" / "brief-7.md")
    assert brief7.meeting_date == "2026-12-15"
    page_html = (ROOT / "brief" / "7" / "index.html").read_text(encoding="utf-8")
    assert 'data-meeting-date="2026-12-15"' in page_html
    assert 'data-meeting-label="Dec. 15, 2026"' in page_html


def test_app_js_includes_pacific_meeting_status_handler() -> None:
    js = (ROOT / "app.js").read_text(encoding="utf-8")
    assert "initMeetingStatus" in js
    assert "America/Los_Angeles" in js
    assert "brief-block--meeting-status--past" in js
    assert "Meeting held" in js


def test_item_26_1274_links_revised_memo_pdf() -> None:
    item_md = (ROOT / "content" / "items" / "26-1274.md").read_text(encoding="utf-8")
    assert 'memo_pdf: "https://sanjose.legistar.com/View.ashx?M=F&ID=16177185&GUID=7820AD49-0D1B-401F-9240-009EB8624982"' in item_md
    item_html = (ROOT / "items" / "26-1274" / "index.html").read_text(encoding="utf-8")
    assert "16177185" in item_html
