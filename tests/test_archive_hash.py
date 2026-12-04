"""An archived source copy in the repo must hash to its document_sha256."""
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import validate_data as vd  # noqa: E402

URL = vd.ARCHIVE_URL_PREFIX + "data/archive/x.pdf"


def setup(tmp_path, content=b"%PDF-1.4 test"):
    (tmp_path / "data" / "archive").mkdir(parents=True)
    (tmp_path / "data" / "archive" / "x.pdf").write_bytes(content)
    return hashlib.sha256(content).hexdigest()


def test_matching_hash_passes(tmp_path):
    h = setup(tmp_path)
    r = vd.Report()
    vd.check_archive_copy(r, tmp_path, "src", {"archived_document_url": URL, "document_sha256": h})
    assert r.errors == []


def test_changed_file_fails(tmp_path):
    setup(tmp_path)
    r = vd.Report()
    vd.check_archive_copy(r, tmp_path, "src", {"archived_document_url": URL, "document_sha256": "0" * 64})
    assert any("hashes to" in e for e in r.errors)


def test_missing_file_fails(tmp_path):
    r = vd.Report()
    vd.check_archive_copy(r, tmp_path, "src", {"archived_document_url": URL, "document_sha256": "0" * 64})
    assert any("not in the repo" in e for e in r.errors)


def test_repo_archives_match():
    report, _ = vd.validate_repo(Path(__file__).resolve().parent.parent)
    assert report.errors == []
