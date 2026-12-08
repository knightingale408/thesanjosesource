"""Outcomes come from the Clerk's minutes, quoted, with tallies that must add up."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import minutes_extract as mx  # noqa: E402
from lint_record_pages import lint_html  # noqa: E402
from render_records import minutes_html  # noqa: E402

PAGES = [tuple(p) for p in json.loads(
    (ROOT / "tests" / "fixtures" / "minutes_2026-11-10_draft.json").read_text(encoding="utf-8")
)]

# Agenda numbers and titles as Legistar lists them (Nov. 10, 2026).
ITEMS = [
    ("2.1", "Approval of City Council Minutes."),
    ("2.2", "Final Adoption of Ordinances."),
    ("2.3", "Approval of Council Committee Minutes."),
    ("2.4", "Mayor and Council Excused Absence Requests."),
    ("2.5", "City Council Travel Reports."),
    ("2.6", "Report from the Council Liaison to the Retirement Boards."),
    ("2.7", "Agreements with Catholic Charities of Santa Clara County and U.S. Department of Housing"),
    ("2.8", "Funding Agreement with the Santa Clara Valley Transportation Authority for the San José"),
    ("2.9", "Annual City Council Referral Status Report for Fiscal Year 2025-2026."),
    ("3.4", "Actions Related to the Conditional Vacation of a Portion of Orchard Parkway."),
    ("3.5", "Actions Related to the Community Facilities District No. 8 (Communications Hill)"),
    ("9.10", "A heading that is not in these minutes"),
]


def results():
    return mx.extract(PAGES, ITEMS)


def test_draft_header_detected():
    assert mx.is_draft(PAGES)


def test_consent_item_quotes_action_and_consent_motion():
    r = results()["2.8"]
    assert r["action_text"].startswith("Resolution No. RES2026-340 was adopted")
    assert r["action_text"].endswith("(11-0-0)")
    assert r["tally"]["numbers"] == "11-0-0" and r["tally"]["valid"]
    assert r["scope"] == "consent"
    assert r["motion"] == "Councilmember Peter Ortiz"
    assert r["second"] == "Councilmember Bien Doan"
    assert r["page"] == "4"
    assert set(r["votes"].values()) == {"yes"}


def test_pulled_consent_item_uses_its_own_motion():
    r = results()["2.9"]
    assert r["scope"] == "item"
    assert r["motion"] == "Councilmember Bien Doan"


def test_split_vote_with_recusal():
    r = results()["3.4"]
    assert r["tally"]["numbers"] == "8-2-0-1"
    assert r["tally"]["groups"] == {"noes": ["Kamei", "Doan"], "recused": ["Foley"]}
    assert r["votes"]["kamei"] == "no" and r["votes"]["doan"] == "no"
    assert r["votes"]["foley"] == "recused" and r["votes"]["cohen"] == "yes"
    assert r["motion"] == "Councilmember David Cohen"


def test_item_with_no_action_has_no_quote():
    assert results()["2.5"]["actions"] == []


def test_number_inside_another_item_is_not_a_heading():
    # "9.10 of Title 9 of the San José Municipal Code" appears inside item 2.2.
    assert "9.10" not in results()


def test_commission_tally_is_not_the_council_vote():
    # 3.5 and 10.x quote commission votes like "(4-0-1-1, Kogura recused ...)".
    for r in results().values():
        tally = r.get("tally") or {}
        if tally:
            assert tally["yes"] + tally["no"] + tally["absent"] + tally["other"] == mx.SEATS


def test_tally_parsing_and_checks():
    t = mx.parse_tally("adopted. (9-0-2; Absent: Foley, Cohen)")
    assert t["valid"] and t["groups"]["absent"] == ["Foley", "Cohen"]
    assert mx.member_votes(t)["foley"] == "absent"
    bad = mx.parse_tally("(9-0-1)")
    assert not bad["valid"] and mx.member_votes(bad) == {}
    unnamed = mx.parse_tally("(10-1-0)")
    assert not unnamed["valid"]  # a no vote must be named


def test_unknown_name_gives_no_member_votes():
    t = mx.parse_tally("(10-1-0; Noes: Smith)")
    assert t["valid"] and mx.member_votes(t) == {}


def test_outcome_word():
    assert mx.outcome_word("Resolution No. RES2026-340 was adopted") == "adopted"
    assert mx.outcome_word("The item was deferred to December 15, 2026.") == "deferred"


def test_rendered_block_is_quote_plus_fields_and_passes_lint():
    r = results()["3.4"]
    record = {
        "minutes_action": r["action_text"],
        "minutes_tally": r["tally"]["numbers"],
        "minutes_noes": "Kamei, Doan",
        "minutes_recused": "Foley",
        "minutes_page": r["page"],
        "minutes_motion": r["motion"],
        "minutes_second": r["second"],
        "minutes_motion_scope": "item",
        "minutes_status": "clerk_draft",
        "minutes_pdf": "https://sanjose.legistar.com/View.ashx?M=M&ID=1",
    }
    html = minutes_html(record)
    assert "<blockquote" in html and "RES2026-342" in html
    assert "Vote as printed: 8-2-0-1." in html and "Noes: Kamei, Doan." in html
    assert "draft minutes" in html
    page = f'<html><body data-state="Recorded">{html}</body></html>'
    assert lint_html(page) == []
