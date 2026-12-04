"""The build refuses a brief that states a dollar with no accepted ledger row."""
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import check_brief_dollars as cbd  # noqa: E402

FIELDS = ["decision_id", "brief", "meeting_date", "agenda_items", "file_numbers", "record_url",
          "document_url", "source_pages", "amount_usd", "amount_unit", "amount_label",
          "brief_amounts", "council_action", "action_recorded_at", "action_source_url",
          "review_status", "notes"]
RECORD = "https://sanjose.legistar.com/LegislationDetail.aspx?ID=1&GUID=ABC"


def make_repo(tmp_path, brief_n, brief_text, rows):
    (tmp_path / "content").mkdir()
    (tmp_path / "data").mkdir()
    (tmp_path / "content" / f"brief-{brief_n}.md").write_text(brief_text, encoding="utf-8")
    with (tmp_path / "data" / "decisions.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in FIELDS})
    return tmp_path


def row(**kw):
    base = dict(decision_id="dec-1", brief="7", meeting_date="2026-12-15", file_numbers="26-1",
                record_url=RECORD, source_pages="p. 1", amount_label="$1 million",
                brief_amounts="$1 million", review_status="accepted")
    base.update(kw)
    return base


def test_dollars_in_strips_trailing_punctuation():
    assert cbd.dollars_in("from $5,430,576, to $12.4 million.") == {"$5,430,576", "$12.4 million"}


def test_dollar_with_no_row_is_refused(tmp_path):
    repo = make_repo(tmp_path, 7, "The deal is $1 million.", [])
    errors, _ = cbd.check(repo)
    assert any("states $1 million with no row" in e for e in errors)


def test_pending_row_is_refused_for_new_briefs(tmp_path):
    repo = make_repo(tmp_path, 7, "The deal is $1 million.", [row(review_status="pending_review")])
    errors, _ = cbd.check(repo)
    assert any("not accepted yet" in e for e in errors)


def test_pending_row_only_warns_for_brief_6(tmp_path):
    repo = make_repo(tmp_path, 6, "The deal is $1 million.", [row(brief="6", review_status="pending_review")])
    errors, warnings = cbd.check(repo)
    assert errors == []
    assert any("not accepted yet" in w for w in warnings)


def test_accepted_row_passes(tmp_path):
    repo = make_repo(tmp_path, 7, "The deal is $1 million.", [row()])
    assert cbd.check(repo) == ([], [])


def test_row_listing_an_amount_the_brief_does_not_state(tmp_path):
    repo = make_repo(tmp_path, 7, "The deal is $1 million.", [row(brief_amounts="$1 million|$2 million")])
    errors, _ = cbd.check(repo)
    assert any("lists $2 million" in e for e in errors)


def test_council_action_needs_a_source(tmp_path):
    repo = make_repo(tmp_path, 7, "The deal is $1 million.",
                     [row(council_action="Approved", action_recorded_at="2026-12-16")])
    errors, _ = cbd.check(repo)
    assert any("action_source_url is empty" in e for e in errors)


def test_briefs_before_6_are_not_checked(tmp_path):
    repo = make_repo(tmp_path, 5, "The deal is $1 million.", [])
    assert cbd.check(repo) == ([], [])


def test_real_repo_passes():
    errors, _ = cbd.check(Path(__file__).resolve().parent.parent)
    assert errors == []
