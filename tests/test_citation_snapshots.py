"""Tests for snapshot_citations.py: reprint diff logic and snapshot/check flow."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import snapshot_citations as sc  # noqa: E402

URL = "https://legistar.granicus.com/sanjose/attachments/aaaa.pdf"


def record(pages):
    return {
        "sha256": "a" * 64,
        "page_count": len(pages),
        "page_sha256": [sc.sha256_hex(p.encode()) for p in pages],
    }


def test_identical_is_not_a_change():
    pages = ["one", "two"]
    diff = sc.compare(record(pages), pages, "a" * 64, pages, 2)
    assert not diff.any_change


def test_rerender_same_text_flags_bytes_only():
    pages = ["one", "two"]
    diff = sc.compare(record(pages), pages, "b" * 64, pages, 2)
    assert diff.bytes_changed and not diff.text_changed and not diff.page_count_changed
    assert "re-render" in sc.format_diff(URL, diff)


def test_inserted_page_shifts_cited_pages():
    old = ["cover", "budget table", "appendix"]
    new = ["cover", "new memo", "budget table", "appendix"]
    diff = sc.compare(record(old), old, "b" * 64, new, 4)
    assert diff.page_count_changed
    assert diff.moved == [(2, 3, 2)]
    assert [(o, n) for o, n, _ in diff.changed] == [(None, 2)]
    report = sc.format_diff(URL, diff)
    assert "pp. 2-3 now point at different text" in report
    assert "Page count: 3 -> 4" in report


def test_text_change_on_one_page_shows_line_diff():
    old = ["cover", "cost $10 million\nschedule 2027"]
    new = ["cover", "cost $12 million\nschedule 2027"]
    diff = sc.compare(record(old), old, "b" * 64, new, 2)
    assert not diff.moved
    (old_p, new_p, lines), = diff.changed
    assert (old_p, new_p) == (2, 2)
    assert "-cost $10 million" in lines and "+cost $12 million" in lines


def test_no_stored_text_skips_text_comparison():
    rec = {"sha256": "a" * 64, "page_count": 2, "page_sha256": []}
    diff = sc.compare(rec, None, "b" * 64, ["x", "y"], 2)
    assert diff.bytes_changed and not diff.text_compared
    assert "not compared" in sc.format_diff(URL, diff)


def test_is_legistar_file():
    assert sc.is_legistar_file("https://sanjose.legistar.com/View.ashx?M=F&ID=1&GUID=X")
    assert sc.is_legistar_file(URL)
    assert not sc.is_legistar_file("https://sanjose.legistar.com/LegislationDetail.aspx?ID=1&GUID=X")
    assert not sc.is_legistar_file("https://www.sanjoseca.gov/home/showdocument?id=1")


def make_pdf(pages):
    pytest.importorskip("pypdf")
    reportlab_canvas = pytest.importorskip("reportlab.pdfgen.canvas")
    import io

    buf = io.BytesIO()
    c = reportlab_canvas.Canvas(buf)
    for text in pages:
        c.drawString(72, 700, text)
        c.showPage()
    c.save()
    return buf.getvalue()


def test_snapshot_then_check_detects_reprint(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sc, "CONTENT_DIR", tmp_path / "content")
    monkeypatch.setattr(sc, "SOURCES_CSV", tmp_path / "sources.csv")
    monkeypatch.setattr(sc, "SNAPSHOT_DIR", tmp_path / "snap")
    monkeypatch.setattr(sc, "MANIFEST", tmp_path / "snap" / "manifest.json")
    monkeypatch.setattr(sc, "TEXT_DIR", tmp_path / "snap" / "text")
    (tmp_path / "content").mkdir()
    (tmp_path / "content" / "brief-1.md").write_text(f"See [report]({URL}).")
    (tmp_path / "sources.csv").write_text(
        "source_id,document_title,page_end,source_document_url,document_sha256\n"
        f"sj-x,Report,,{URL},\n"
    )
    original = make_pdf(["Cost 10 million", "Schedule 2027"])
    reprint = make_pdf(["Cover", "Cost 12 million", "Schedule 2027"])

    assert sc.cmd_snapshot(False, fetcher=lambda u: sc.Fetched(data=original)) == 0
    manifest = sc.load_manifest()
    assert manifest["snapshots"][URL]["page_count"] == 2
    assert sc.sha256_hex(original) in (tmp_path / "sources.csv").read_text()

    assert sc.cmd_check(False, False, fetcher=lambda u: sc.Fetched(data=original)) == 0
    assert sc.cmd_check(False, False, fetcher=lambda u: sc.Fetched(data=reprint)) == 1
    assert "REPRINT DETECTED" in capsys.readouterr().out
    # A download failure warns but does not fail or touch the snapshot.
    assert sc.cmd_check(False, False, fetcher=lambda u: sc.Fetched(error="HTTP 403")) == 0
    assert sc.load_manifest() == manifest


def test_sources_hash_mismatch_is_an_error(tmp_path, monkeypatch):
    monkeypatch.setattr(sc, "SOURCES_CSV", tmp_path / "sources.csv")
    monkeypatch.setattr(sc, "TEXT_DIR", tmp_path / "text")
    (tmp_path / "sources.csv").write_text(
        "source_id,page_end,source_document_url,document_sha256\n" f"sj-x,9,{URL},{'c' * 64}\n"
    )
    manifest = {"snapshots": {URL: {"sha256": "a" * 64, "page_count": 4, "text_extracted": False}}}
    errors, _ = sc.manifest_problems(manifest, {URL: {}})
    assert any("differs from the snapshot" in e for e in errors)
    assert any("cites p. 9" in e for e in errors)
