"""Per-brief social card images and Open Graph wiring."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import build  # noqa: E402
import generate_og_cards  # noqa: E402

OG_IMAGE_RE = re.compile(
    r'<meta property="og:image" content="(https://thesanjosesource\.com/assets/[^"]+)"'
)
TWITTER_IMAGE_RE = re.compile(
    r'<meta name="twitter:image" content="(https://thesanjosesource\.com/assets/[^"]+)"'
)
TWITTER_CARD_RE = re.compile(
    r'<meta name="twitter:card" content="summary_large_image"'
)


def test_each_brief_has_dedicated_social_card_file():
    briefs = [b for b in build.discover_briefs() if b.kind == "brief"]
    assert briefs
    for brief in briefs:
        path = generate_og_cards.card_path(brief)
        assert path.is_file(), f"Missing social card for brief {brief.number}: {path}"
        assert path.stat().st_size > 1000
        from PIL import Image

        with Image.open(path) as img:
            assert img.size == (1200, 630)


def test_brief_html_points_og_and_twitter_at_dedicated_card():
    for brief in build.discover_briefs():
        if brief.kind != "brief":
            continue
        html = (ROOT / "brief" / str(brief.number) / "index.html").read_text(encoding="utf-8")
        expected = f"https://thesanjosesource.com/assets/og/brief-{brief.number}.jpg"
        assert OG_IMAGE_RE.search(html).group(1) == expected
        assert TWITTER_IMAGE_RE.search(html).group(1) == expected
        assert TWITTER_CARD_RE.search(html)
        assert f'og:image:alt" content="{brief.title}' in html or brief.title in html
        assert 'content="1200"' in html
        assert 'content="630"' in html


def test_og_stat_must_come_from_brief_text():
    brief = next(b for b in build.discover_briefs() if b.number == 4)
    original = brief.og_stat
    brief.og_stat = "$999 billion invented"
    try:
        try:
            generate_og_cards.resolve_stat(brief)
            assert False, "expected ValueError for fabricated og_stat"
        except ValueError as exc:
            assert "not found" in str(exc)
    finally:
        brief.og_stat = original


def test_brief_pages_have_copy_link_and_post_on_x():
    html = (ROOT / "brief" / "7" / "index.html").read_text(encoding="utf-8")
    assert 'data-copy-url="https://thesanjosesource.com/brief/7/"' in html
    assert ">Post on X</a>" in html
    assert "x.com/intent/post?" in html
    assert html.count('data-copy-url="') == 1
    assert "Share on X" not in html


def test_brief_pages_have_compact_top_signup_and_bottom_embed():
    html = (ROOT / "brief" / "4" / "index.html").read_text(encoding="utf-8")
    assert "brief-subscribe-compact" in html
    assert "https://thesanjosesource.substack.com/subscribe" in html
    assert html.index("brief-subscribe-compact") < html.index('class="brief-block')
    assert "substack.com/embed" in html


def test_homepage_signup_is_in_hero():
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    hero_pos = html.index('class="hero"')
    subscribe_pos = html.index('id="subscribe"')
    latest_pos = html.index("build:hero-latest-start")
    main_pos = html.index('<main id="main">')
    assert hero_pos < subscribe_pos < latest_pos < main_pos
    assert "Get the free brief every Council week" in html[subscribe_pos:main_pos]
    assert "substack.com/embed" in html[subscribe_pos:main_pos]
    assert "thesanjosesource.substack.com/subscribe" in html[subscribe_pos:main_pos]
    # Default site card remains for the homepage.
    assert 'og:image" content="https://thesanjosesource.com/assets/og.jpg"' in html


def test_site_wide_og_jpg_still_present():
    assert (ROOT / "assets" / "og.jpg").is_file()
