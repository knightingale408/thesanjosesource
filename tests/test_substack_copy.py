"""Mirror copy must match the site word for word (Dec 8, 2026 mirror bugs)."""
import html
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

from build import inline_markdown  # noqa: E402
import substack_copy  # noqa: E402


def _text(fragment: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", fragment))


def test_code_span_ampersand_escaped_once():
    out = inline_markdown("form `MeetingDetail.aspx?LEGID=1&GID=317` here")
    assert "&amp;amp;" not in out
    assert _text(out) == "form MeetingDetail.aspx?LEGID=1&GID=317 here"


def test_code_span_inside_link_label():
    out = inline_markdown("[`a&b`](https://example.com/?x=1&y=2)")
    assert _text(out) == "a&b"
    assert 'href="https://example.com/?x=1&amp;y=2"' in out


def test_bold_label_keeps_comma():
    out = inline_markdown("**Update, December 1, 2026:** the deadline passed.")
    assert _text(out) == "Update, December 1, 2026: the deadline passed."


def test_substack_body_keeps_comma_and_no_double_escape():
    brief = substack_copy.load(4)
    body = substack_copy.body_html(brief, include_corrections=True)
    text = _text(body)
    assert "Update, December 1, 2026:" in text
    assert "&amp;" not in text
    assert "Corrections and updates</h2>" in body


def test_new_post_drops_corrections_list():
    brief = substack_copy.load(4)
    body = substack_copy.body_html(brief, include_corrections=False)
    assert "Corrections and updates</h2>" not in body
    assert "What matters this week" in _text(body)
    assert "Update, December 1, 2026:" not in _text(body)  # top notes go stale (Dec 17)


def test_new_post_drops_parts_that_go_stale():
    """Jay, Dec 17, 2026: Substack holds nothing that may need updating later."""
    body = substack_copy.body_html(substack_copy.load(7), include_corrections=False)
    text = _text(body)
    for gone in ("What happens next", "How to weigh in", "eComment", "12:56 p.m.", "Update, December"):
        assert gone not in text
    assert "Sources" in text
    assert substack_copy.volatile_hits(body) == []


def test_new_post_points_to_web_page_for_current_details():
    page = substack_copy.render_page(substack_copy.load(7), include_corrections=False, prefix=False)
    assert "kept current on the web page" in page
    assert "Jay's exception" not in page


def test_leftover_stale_wording_stops_without_jays_ack(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(substack_copy, "OUT_DIR", tmp_path)
    assert substack_copy.main(["1"]) == 2  # Brief 1 names a 1:30 p.m. committee time
    assert "1:30 p.m." in capsys.readouterr().err
    assert not (tmp_path / "brief-1.html").exists()
    assert substack_copy.main(["1", "--ack", "Jay OK the meeting time"]) == 0
    assert "Jay's exception:</strong> Jay OK the meeting time" in (tmp_path / "brief-1.html").read_text()


def test_edit_mode_keeps_notes_and_corrections():
    body = substack_copy.body_html(substack_copy.load(7), include_corrections=True)
    assert "What happens next" in _text(body)


def test_x_post_fits_and_links_www():
    for number in (4, 7):
        post = substack_copy.x_post(substack_copy.load(number))
        assert substack_copy.x_length(post) <= 280
        assert post.endswith(f"https://thesanjosesource.com/brief/{number}/")


def test_update_by_date_uses_update_url(tmp_path, monkeypatch):
    brief = substack_copy.load("2026-12-14")
    assert brief.kind == "update"
    assert substack_copy.brief_url(brief) == "https://thesanjosesource.com/update/2026-12-14/"
    assert "/update/2026-12-14/" in substack_copy.x_post(brief)
    page = substack_copy.render_page(brief, include_corrections=False, prefix=True)
    assert "This update is also on the web" in page
    assert "Brief #" not in page
    assert substack_copy.out_name(brief) == "update-2026-12-14.html"


def test_brief_number_as_string_still_loads():
    assert substack_copy.load("7").number == 7


def test_stale_wording_in_dek_stops(tmp_path, monkeypatch, capsys):
    brief = substack_copy.load("2026-12-21")
    brief.dek = "Comments due 5 p.m. Monday."
    assert substack_copy.header_hits(brief)
