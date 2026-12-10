import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "classify_release", Path(__file__).resolve().parents[1] / ".github" / "scripts" / "classify_release.py")
cr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cr)

BRIEF = "---\ntitle: Brief\n---\nBody\n"
DRAFT = "---\ntitle: Explainer\ndraft: true\n---\nBody\n"
PAGE = "<html><head><title>x</title></head></html>"
NOINDEX = '<html><head><meta name="robots" content="noindex"></head></html>'


def run(changes, base, head):
    return cr.classify(changes, lambda p: base.get(p, ""), lambda p: head.get(p, ""))


def test_new_brief_is_new_content():
    reasons = run([("A", "content/brief-8.md"), ("A", "brief/8/index.html")],
                  {}, {"content/brief-8.md": BRIEF, "brief/8/index.html": PAGE})
    assert "new page source: content/brief-8.md" in reasons


def test_new_update_is_new_content():
    assert run([("A", "content/update-2026-12-21.md")], {}, {"content/update-2026-12-21.md": BRIEF})


def test_draft_going_public_is_new_content():
    reasons = run([("M", "content/budget-basics.md"), ("M", "budget-basics/index.html")],
                  {"content/budget-basics.md": DRAFT, "budget-basics/index.html": NOINDEX},
                  {"content/budget-basics.md": BRIEF, "budget-basics/index.html": PAGE})
    assert "draft going public: content/budget-basics.md" in reasons
    assert "noindex removed: budget-basics/index.html" in reasons


def test_new_draft_page_is_not_new_content():
    assert run([("A", "content/explainer.md"), ("A", "explainer/index.html")],
               {}, {"content/explainer.md": DRAFT, "explainer/index.html": NOINDEX}) == []


def test_correction_to_published_brief_is_not_new_content():
    assert run([("M", "content/brief-6.md"), ("M", "brief/6/index.html"), ("M", "corrections/index.html")],
               {"content/brief-6.md": BRIEF, "brief/6/index.html": PAGE, "corrections/index.html": PAGE},
               {"content/brief-6.md": BRIEF + "fix\n", "brief/6/index.html": PAGE + " ",
                "corrections/index.html": PAGE + " "}) == []


def test_formatting_data_and_record_pages_are_not_new_content():
    assert run([("M", "styles.css"), ("M", "public-data/projects.json"), ("A", "items/26-1400/index.html"),
                ("A", "meetings/2026-12-15/index.html"), ("M", ".github/workflows/publish.yml")],
               {}, {"items/26-1400/index.html": PAGE, "meetings/2026-12-15/index.html": PAGE}) == []


def test_new_hand_written_page_is_new_content():
    assert run([("A", "answers/index.html")], {}, {"answers/index.html": PAGE}) == ["new page: answers/index.html"]


def test_readme_and_deletes_ignored():
    assert run([("A", "content/README.md"), ("D", "content/brief-9.md")], {}, {"content/README.md": BRIEF}) == []


def test_binary_and_data_files_are_never_read():
    def boom(path):
        raise AssertionError(f"read {path}")
    assert cr.classify([("A", "data/archive/sj-26-1076.pdf"), ("M", "data/sources.csv"),
                        ("M", "public-data/projects.json")], boom, boom) == []


def test_show_reads_a_binary_file_without_crashing(tmp_path):
    import subprocess
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "x.html").write_bytes(b"<html>\xe2\x28\xa1</html>")
    subprocess.run(["git", "-C", str(tmp_path), "add", "x.html"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "x"], check=True)
    import os
    cwd = os.getcwd()
    os.chdir(tmp_path)
    try:
        assert "<html>" in cr.show("HEAD", "x.html")
    finally:
        os.chdir(cwd)
