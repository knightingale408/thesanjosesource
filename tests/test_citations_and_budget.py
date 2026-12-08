"""Tests for Step 8 citation check and Step 10 budget archive checklist."""

import csv
import importlib.util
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


citations = _load("check_citations", "scripts/check_citations.py")
record_lib = _load("record_lib_cit", "scripts/record_lib.py")


def test_check_citations_passes_on_real_repo_with_full_archive_coverage():
    errors, warnings, coverage = citations.run_check(ROOT)
    assert errors == [], errors
    assert coverage["total"] >= 9
    assert coverage["archived"] == coverage["total"]
    assert coverage["hashed"] == coverage["total"]
    # Default report mode exits 0 even if non-blocking warnings exist
    assert citations.main([str(ROOT)]) == 0


def test_check_citations_flags_unquoted_item_dollar_and_missing_archive(tmp_path: Path):
    (tmp_path / "content" / "items").mkdir(parents=True)
    (tmp_path / "data").mkdir(parents=True)
    (tmp_path / "content" / "items" / "26-9999.md").write_text(
        record_lib.dump_record(
            {
                "file": "26-9999",
                "title": "Sample Item",
                "recommendation": "Authorize $500,000 contract.",
                "update_note": "Added $999,999 figure not in memo.",
                "minutes_tally": "9-0-1",
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "data" / "sources.csv").write_text(
        "source_id,document_title,archived_document_url,document_sha256\n"
        "src-missing,Missing Archive,,\n",
        encoding="utf-8",
    )
    errors, warnings, coverage = citations.run_check(tmp_path)
    assert errors == []
    assert any("$999,999" in w for w in warnings), warnings
    assert any("sums to 10" in w for w in warnings), warnings
    assert any("no archived_document_url" in w for w in warnings), warnings
    assert coverage == {"total": 1, "archived": 0, "hashed": 0}
    # Report mode exits 0; --strict exits 1
    assert citations.main([str(tmp_path)]) == 0
    assert citations.main([str(tmp_path), "--strict"]) == 1


def test_budget_documents_checklist_schema_and_archived_links():
    csv_path = ROOT / "data" / "budget-documents.csv"
    assert csv_path.is_file()
    with csv_path.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) >= 8
    ids = {r["document_id"] for r in rows}
    assert "sj-debt-report-2025-26" in ids
    assert "sj-annual-report-2025-26" in ids
    assert "sj-adopted-operating-2027-28" in ids

    with (ROOT / "data" / "sources.csv").open(encoding="utf-8", newline="") as fh:
        source_ids = {r["source_id"] for r in csv.DictReader(fh)}

    for r in rows:
        assert r["archived"] in {"yes", "no"}
        if r["archived"] == "yes":
            assert r["source_id"] in source_ids, r
