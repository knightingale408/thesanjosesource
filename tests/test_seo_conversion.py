"""SEO metadata, structured data, sitemap lastmod, and search-to-subscriber CTA checks."""

import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JSON_LD_RE = re.compile(
    r'<script[^>]+type="application/ld\+json"[^>]*>(.*?)</script>',
    re.IGNORECASE | re.DOTALL,
)


def parse_json_ld(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    m = JSON_LD_RE.search(text)
    assert m, f"Missing JSON-LD script in {path}"
    return json.loads(m.group(1))


def test_homepage_json_ld_has_organization_website_and_social_links():
    data = parse_json_ld(ROOT / "index.html")
    types = {node.get("@type") for node in data.get("@graph", [])}
    assert {"NewsMediaOrganization", "WebSite"}.issubset(types)
    org = next(n for n in data["@graph"] if n.get("@type") == "NewsMediaOrganization")
    same_as = set(org.get("sameAs", []))
    assert "https://www.facebook.com/TheSanJoseSource/" in same_as
    assert "https://github.com/knightingale408/thesanjosesource" in same_as
    assert "https://thesanjosesource.substack.com/" in same_as
    assert "https://x.com/SanJoseSource" in same_as


def test_tracker_has_dataset_json_ld_and_subscribe_cta():
    path = ROOT / "tracker" / "index.html"
    data = parse_json_ld(path)
    types = {node.get("@type") for node in data.get("@graph", [])}
    assert {"Dataset", "BreadcrumbList"}.issubset(types)
    dataset = next(n for n in data["@graph"] if n.get("@type") == "Dataset")
    urls = [d.get("contentUrl") for d in dataset.get("distribution", [])]
    assert "https://thesanjosesource.com/public-data/projects.json" in urls
    publisher = dataset.get("publisher", {})
    # Plain Organization, as in Google's Dataset docs; Search Console still flagged the NewsMediaOrganization subtype (Dec 18, 2026).
    assert publisher.get("@type") == "Organization"
    assert publisher.get("name") == "The San Jose Source"
    assert dataset.get("license") == "https://thesanjosesource.com/about/#reuse"
    about = (ROOT / "about" / "index.html").read_text(encoding="utf-8")
    assert 'id="reuse"' in about
    html = path.read_text(encoding="utf-8")
    assert "https://thesanjosesource.substack.com/subscribe" in html


def test_item_pages_have_descriptive_titles_json_ld_and_subscribe_cta():
    path = ROOT / "items" / "26-1279" / "index.html"
    html = path.read_text(encoding="utf-8")
    assert "<title>File 26-1279:" in html
    assert "Official title, meeting, section, state, and Legistar links." not in html
    assert "https://thesanjosesource.substack.com/subscribe" in html
    assert "Covered in our reporting" in html
    assert "../../brief/6/" in html
    data = parse_json_ld(path)
    types = {node.get("@type") for node in data.get("@graph", [])}
    assert {"WebPage", "BreadcrumbList"}.issubset(types)


def test_meetings_index_search_title_names_agendas_only_in_title():
    html = (ROOT / "meetings" / "index.html").read_text(encoding="utf-8")
    assert "<title>San José City Council meeting agendas | The San Jose Source</title>" in html
    # Dec 18, 2026 title test: heading and share titles stay unchanged.
    assert '<h1 class="brief__title reveal" data-reveal>San José City Council meetings</h1>' in html
    assert '<meta property="og:title" content="San José City Council meetings | The San Jose Source" />' in html


def test_meeting_pages_have_descriptive_titles_json_ld_and_subscribe_cta():
    path = ROOT / "meetings" / "2026-12-08" / "index.html"
    html = path.read_text(encoding="utf-8")
    assert "<title>Dec. 8, 2026 Council agenda (9 items) | The San Jose Source</title>" in html
    assert len(re.search(r"<title>([^<]*)</title>", html).group(1)) <= 60
    assert "https://thesanjosesource.substack.com/subscribe" in html
    data = parse_json_ld(path)
    types = {node.get("@type") for node in data.get("@graph", [])}
    assert {"CollectionPage", "BreadcrumbList"}.issubset(types)


def test_search_titles_stay_under_sixty_characters():
  samples = [
      ROOT / "items" / "26-1279" / "index.html",
      ROOT / "meetings" / "2026-12-01" / "index.html",
      ROOT / "brief" / "4" / "index.html",
      ROOT / "brief" / "7" / "index.html",
      ROOT / "update" / "2026-11-17" / "index.html",
  ]
  for path in samples:
      html = path.read_text(encoding="utf-8")
      title = re.search(r"<title>([^<]*)</title>", html).group(1)
      assert len(title) <= 60, f"{path.relative_to(ROOT)} title too long: {len(title)} ({title!r})"


def test_sitemap_includes_deterministic_lastmod_for_record_pages():
    root = ET.parse(ROOT / "sitemap.xml").getroot()
    ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
    by_loc = {}
    for url_el in root.findall(f"{ns}url"):
        loc = url_el.findtext(f"{ns}loc", "").strip()
        lastmod = url_el.findtext(f"{ns}lastmod", "").strip()
        by_loc[loc] = lastmod
    assert by_loc.get("https://thesanjosesource.com/items/26-1279/"), "Missing lastmod on item URL"
    assert by_loc.get("https://thesanjosesource.com/meetings/2026-12-08/"), "Missing lastmod on meeting URL"
    assert by_loc.get("https://thesanjosesource.com/brief/6/"), "Missing lastmod on brief URL"
    assert by_loc.get("https://thesanjosesource.com/"), "Missing lastmod on homepage URL"
