"""Tests for Q1 Batch 2 tools: Civic Deadlines (.ics), Vendor Index, and 1-page Print Brief."""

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


cal = _load("build_calendar", "scripts/build_calendar.py")
vendors = _load("build_vendors", "scripts/build_vendors.py")
print_brief = _load("render_print_brief", "scripts/render_print_brief.py")


def test_build_calendar_produces_valid_rfc5545_feed(tmp_path: Path):
    ics_text, count = cal.render_ics(ROOT, dtstamp="20261208T120000Z")
    assert count >= 7  # 3 meetings x 2 (meeting + deadline) + Budget Night 2027-06-15
    assert ics_text.startswith("BEGIN:VCALENDAR\r\n")
    assert ics_text.endswith("END:VCALENDAR\r\n")
    assert "BEGIN:VTIMEZONE\r\n" in ics_text
    assert "UID:council-meeting-2026-12-08@thesanjosesource.com" in ics_text
    assert "UID:comment-deadline-2026-12-08@thesanjosesource.com" in ics_text
    assert "UID:budget-night-2027-06-15@thesanjosesource.com" in ics_text
    # Every line folded to <= 75 UTF-8 octets
    for line in ics_text.split("\r\n"):
        assert len(line.encode("utf-8")) <= 75, line

    out = tmp_path / "calendar.ics"
    assert cal.main([str(ROOT), "--out", str(out)]) == 0
    assert out.is_file()


def test_build_vendors_extracts_real_city_vendors_and_excludes_non_vendors(tmp_path: Path):
    index = vendors.build_vendor_index(ROOT)
    assert index["vendor_count"] >= 18
    names = {v["name"] for v in index["vendors"]}
    assert "Black & Veatch Corporation" in names
    assert "Clear Channel Outdoor, LLC" in names
    assert "Sacred Heart Community Service" in names
    # No lowercase filler false positives
    assert all(n[0].isupper() for n in names)

    # Check JSON + CSV export CLI
    j_out = tmp_path / "vendors.json"
    c_out = tmp_path / "vendors.csv"
    assert vendors.main([str(ROOT), "--json-out", str(j_out), "--csv-out", str(c_out)]) == 0
    data = json.loads(j_out.read_text(encoding="utf-8"))
    assert data["vendor_count"] == index["vendor_count"]
    assert "Black & Veatch Corporation" in c_out.read_text(encoding="utf-8")


def test_render_print_brief_and_iso18004_qr_code(tmp_path: Path):
    # Standard ISO/IEC 18004 format string for EC-L (01), Mask 0 (000) is 0x77C4
    assert print_brief.qr_format_bits(ec_bits=0b01, mask=0) == 0b111011111000100

    mat = print_brief.qr_matrix("https://thesanjosesource.com/brief/7/")
    size = len(mat)
    assert size == 29  # Version 3 (37 bytes -> V3-L capacity 53 bytes)
    # Verify top-left 7x7 finder pattern outer ring and 3x3 center
    assert all(mat[0][c] for c in range(7))
    assert all(mat[6][c] for c in range(7))
    assert all(mat[r][c] for r in range(2, 5) for c in range(2, 5))
    # Dark module at (4*version + 9, 8) = (21, 8)
    assert mat[21][8] is True

    html_out = tmp_path / "brief-7.html"
    assert print_brief.main(["--brief", "7", "--out", str(html_out)]) == 0
    html_text = html_out.read_text(encoding="utf-8")
    assert "Council weighs handing the airport connector project to VTA" in html_text
    assert "$7.8 million" in html_text
    assert "<svg " in html_text and "https://thesanjosesource.com/brief/7/" in html_text
