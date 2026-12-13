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
    assert "Update, December 1, 2026:" in _text(body)  # top notes stay


def test_x_post_fits_and_links_www():
    for number in (4, 7):
        post = substack_copy.x_post(substack_copy.load(number))
        assert substack_copy.x_length(post) <= 280
        assert post.endswith(f"https://www.thesanjosesource.com/brief/{number}/")
