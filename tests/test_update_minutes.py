"""Step 7 tests: minutes URL detection, Clerk minutes parsing, and in-place URL updates."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def _load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

um = _load("update_minutes", "scripts/update_minutes.py")
lib = _load("record_lib_um", "scripts/record_lib.py")
render = _load("render_records_um", "scripts/render_records.py")
lint = _load("lint_record_pages_um", "scripts/lint_record_pages.py")

SAMPLE_MINUTES_URL = (
    "https://sanjose.legistar.com/View.ashx?M=M&ID=1427104"
    "&GUID=66FA99F3-7A7A-4CC3-AF10-7E28B31FC823&G=920296E4-80BE-4CA2-A78F-32C5EFCF78AF"
)

SAMPLE_MINUTES_TEXT = """
DRAFT MINUTES OF THE CITY COUNCIL
SAN JOSE, CALIFORNIA
TUESDAY, DECEMBER 1, 2026

2. CONSENT CALENDAR
Action: Upon motion by Councilmember Bien Doan, seconded by Councilmember Anthony Tordillos and carried unanimously, the Consent Calendar was approved and the below listed actions were taken as indicated. (9-0-2; Absent: Foley, Cohen)

2.8 26-1183 Retroactive Approval of Free Use for Tunnel of Terror Event.
Resolution No. RES2026-355 was adopted.

6.1 26-1195 Wastewater Plant HVAC Contract with Blocka Construction.
Action: Upon motion by Councilmember Bien Doan, seconded by Councilmember Domingo Candelas and carried unanimously, the contract award was approved. (9-0-2; Absent: Foley, Cohen)

8.1 26-1251 Construction-Tax Exemption Ordinance for Affordable Housing.
Action: Upon motion by Councilmember Anthony Tordillos, seconded by Councilmember Michael Mulcahy and carried unanimously, Ordinance No. 31380 was passed for publication. (10-0-1; Absent: Foley)
"""


def test_parse_minutes_url_extracts_guid_link_and_ignores_missing_guid():
    html_with_link = (
        '<a href="View.ashx?M=M&amp;ID=1427104&amp;GUID=66FA99F3-7A7A-4CC3-AF10-7E28B31FC823'
        '&amp;G=920296E4-80BE-4CA2-A78F-32C5EFCF78AF">Minutes</a>'
    )
    assert um.parse_minutes_url(html_with_link) == SAMPLE_MINUTES_URL
    assert um.parse_minutes_url('<a href="View.ashx?M=M&amp;ID=1427104">Minutes</a>') == ""
    assert um.parse_minutes_url("<p>Not available</p>") == ""


def test_parse_minutes_outcomes_handles_consent_and_individual_items():
    outcomes = um.parse_minutes_outcomes(
        SAMPLE_MINUTES_TEXT,
        ["2.8", "6.1", "8.1"],
        sections_by_agenda={"2.8": "Consent Agenda", "6.1": "Public Works", "8.1": "Housing"},
    )
    assert outcomes["2.8"]["consent"] is True
    assert outcomes["2.8"]["tally"] == "9-0-2"
    assert outcomes["2.8"]["absent"] == "Foley, Cohen"
    assert "Resolution No. RES2026-355" in outcomes["2.8"]["enactments"]

    assert outcomes["6.1"]["consent"] is False
    assert outcomes["6.1"]["tally"] == "9-0-2"
    assert "Blocka" not in outcomes["6.1"]["mover"]
    assert "Bien Doan" in outcomes["6.1"]["mover"]

    assert outcomes["8.1"]["consent"] is False
    assert outcomes["8.1"]["tally"] == "10-0-1"
    assert outcomes["8.1"]["absent"] == "Foley"
    assert "Ordinance No. 31380" in outcomes["8.1"]["enactments"]


def test_apply_minutes_update_leaves_state_alone_when_no_minutes(tmp_path: Path):
    (tmp_path / "content" / "meetings").mkdir(parents=True)
    (tmp_path / "content" / "items").mkdir(parents=True)
    meeting = {
        "kind": "meeting",
        "date": "2026-12-01",
        "body": "City Council",
        "state": "Outcome not posted",
        "agenda_status": "Final",
        "minutes_status": "Draft",
        "legistar_url": "https://sanjose.legistar.com/MeetingDetail.aspx?ID=1427104&GUID=66FA99F3-7A7A-4CC3-AF10-7E28B31FC823",
        "agenda_pdf": "https://legistar.granicus.com/sanjose/meetings/2026/12/8126_A.pdf",
        "minutes_pdf": "",
        "as_of": "2026-12-03T17:45:03-08:00",
        "amended": "",
        "files": ["26-1251"],
    }
    item = {
        "kind": "item",
        "file": "26-1251",
        "meeting": "2026-12-01",
        "section": "Housing",
        "state": "Outcome not posted",
        "agenda_number": "8.1",
        "matter_status": "Agenda Ready",
        "title": "Construction-Tax Exemption Ordinance for Affordable Housing.",
        "legistar_url": "https://sanjose.legistar.com/LegislationDetail.aspx?ID=8323521&GUID=E7573319-D5C3-42EF-8B84-3686511EEBD6",
        "agenda_pdf": meeting["agenda_pdf"],
        "minutes_pdf": "",
        "as_of": meeting["as_of"],
        "amended": "",
        "attachments": [],
    }
    (tmp_path / "content" / "meetings" / "2026-12-01.md").write_text(lib.dump_record(meeting), encoding="utf-8")
    (tmp_path / "content" / "items" / "26-1251.md").write_text(lib.dump_record(item), encoding="utf-8")

    res = um.apply_minutes_update(
        tmp_path,
        "2026-12-01",
        minutes_url="",
        minutes_text="",
        update_date="2026-12-06",
        as_of_stamp="2026-12-06T14:00:00-08:00",
        apply=True,
    )
    assert res["changed"] is False
    reloaded = lib.load_record((tmp_path / "content" / "items" / "26-1251.md").read_text(encoding="utf-8"))
    assert reloaded["state"] == "Outcome not posted"


def test_apply_minutes_update_updates_same_urls_and_passes_neutrality_lint(tmp_path: Path):
    (tmp_path / "content" / "meetings").mkdir(parents=True)
    (tmp_path / "content" / "items").mkdir(parents=True)
    meeting = {
        "kind": "meeting",
        "date": "2026-12-01",
        "body": "City Council",
        "state": "Outcome not posted",
        "agenda_status": "Final",
        "minutes_status": "Draft",
        "legistar_url": "https://sanjose.legistar.com/MeetingDetail.aspx?ID=1427104&GUID=66FA99F3-7A7A-4CC3-AF10-7E28B31FC823",
        "agenda_pdf": "https://legistar.granicus.com/sanjose/meetings/2026/12/8126_A.pdf",
        "minutes_pdf": "",
        "as_of": "2026-12-03T17:45:03-08:00",
        "amended": "",
        "files": ["26-1183", "26-1251"],
    }
    items = [
        {
            "kind": "item",
            "file": "26-1183",
            "meeting": "2026-12-01",
            "section": "Consent Agenda",
            "state": "Outcome not posted",
            "agenda_number": "2.8",
            "matter_status": "Agenda Ready",
            "title": "Retroactive Approval of Free Use for Tunnel of Terror Event.",
            "legistar_url": "https://sanjose.legistar.com/LegislationDetail.aspx?ID=8307101&GUID=8E675B70-06CB-4536-899A-9BB198C253D4",
            "agenda_pdf": meeting["agenda_pdf"],
            "minutes_pdf": "",
            "as_of": meeting["as_of"],
            "amended": "",
            "attachments": [],
        },
        {
            "kind": "item",
            "file": "26-1251",
            "meeting": "2026-12-01",
            "section": "Housing",
            "state": "Outcome not posted",
            "agenda_number": "8.1",
            "matter_status": "Agenda Ready",
            "title": "Construction-Tax Exemption Ordinance for Affordable Housing.",
            "legistar_url": "https://sanjose.legistar.com/LegislationDetail.aspx?ID=8323521&GUID=E7573319-D5C3-42EF-8B84-3686511EEBD6",
            "agenda_pdf": meeting["agenda_pdf"],
            "minutes_pdf": "",
            "as_of": meeting["as_of"],
            "amended": "",
            "attachments": [],
        },
    ]
    (tmp_path / "content" / "meetings" / "2026-12-01.md").write_text(lib.dump_record(meeting), encoding="utf-8")
    for it in items:
        (tmp_path / "content" / "items" / f"{it['file']}.md").write_text(lib.dump_record(it), encoding="utf-8")

    res = um.apply_minutes_update(
        tmp_path,
        "2026-12-01",
        minutes_url=SAMPLE_MINUTES_URL,
        minutes_text=SAMPLE_MINUTES_TEXT,
        update_date="2026-12-06",
        as_of_stamp="2026-12-06T14:00:00-08:00",
        apply=True,
    )
    assert res["changed"] is True
    assert res["draft"] is True
    assert res["items_updated"] == 2
    assert res["outcomes_parsed"] == 2

    updated_meeting = lib.load_record((tmp_path / "content" / "meetings" / "2026-12-01.md").read_text(encoding="utf-8"))
    assert updated_meeting["state"] == "Recorded"
    assert updated_meeting["minutes_pdf"] == SAMPLE_MINUTES_URL

    updated_item = lib.load_record((tmp_path / "content" / "items" / "26-1183.md").read_text(encoding="utf-8"))
    assert updated_item["state"] == "Recorded"
    assert "9-0-2" in updated_item["update_note"]
    assert "Resolution No. RES2026-355" in updated_item["update_note"]

    # Render generated HTML and confirm neutrality lint passes cleanly!
    render.render_all(tmp_path, head_extras='    <meta name="referrer" content="strict-origin-when-cross-origin" />\n')
    pages = lint.iter_record_pages(tmp_path)
    assert pages
    assert lint.lint_files(pages) == []


def test_apply_minutes_update_writes_votes_csv_without_overwriting_and_generates_spot_check(tmp_path: Path):
    import csv

    (tmp_path / "content" / "meetings").mkdir(parents=True)
    (tmp_path / "content" / "items").mkdir(parents=True)
    (tmp_path / "data").mkdir(parents=True)

    # Seed existing votes.csv row for 6.1 that must NOT be overwritten
    with (tmp_path / "data" / "votes.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["meeting_date", "item_number", "item_title", "money_amount", "outcome", *um.MEMBER_SLUGS, "minutes_status", "minutes_url", "brief_url"])
        w.writerow(["2026-12-01", "6.1", "Existing manual row", "11248000", "approved", *(["yes"] * 11), "clerk_draft", SAMPLE_MINUTES_URL, ""])

    meeting = {
        "kind": "meeting",
        "date": "2026-12-01",
        "body": "City Council",
        "state": "Outcome not posted",
        "agenda_status": "Final",
        "minutes_status": "Draft",
        "legistar_url": "https://sanjose.legistar.com/MeetingDetail.aspx?ID=1427104&GUID=66FA99F3-7A7A-4CC3-AF10-7E28B31FC823",
        "agenda_pdf": "https://legistar.granicus.com/sanjose/meetings/2026/12/8126_A.pdf",
        "minutes_pdf": "",
        "as_of": "2026-12-03T17:45:03-08:00",
        "amended": "",
        "files": ["26-1195", "26-1251"],
    }
    items = [
        {
            "kind": "item",
            "file": "26-1195",
            "meeting": "2026-12-01",
            "section": "Public Works",
            "state": "Outcome not posted",
            "agenda_number": "6.1",
            "title": "Wastewater Plant HVAC Contract with Blocka Construction.",
            "recommendation": "Award the $11,248,000 contract to Blocka Construction.",
            "legistar_url": "https://sanjose.legistar.com/LegislationDetail.aspx?ID=8307102&GUID=8E675B70-06CB-4536-899A-9BB198C253D5",
            "agenda_pdf": meeting["agenda_pdf"],
            "minutes_pdf": "",
            "as_of": meeting["as_of"],
            "amended": "",
            "attachments": [],
        },
        {
            "kind": "item",
            "file": "26-1251",
            "meeting": "2026-12-01",
            "section": "Housing",
            "state": "Outcome not posted",
            "agenda_number": "8.1",
            "title": "Construction-Tax Exemption Ordinance for Affordable Housing.",
            "recommendation": "Approve $500,000 affordable housing tax exemption ordinance.",
            "legistar_url": "https://sanjose.legistar.com/LegislationDetail.aspx?ID=8323521&GUID=E7573319-D5C3-42EF-8B84-3686511EEBD6",
            "agenda_pdf": meeting["agenda_pdf"],
            "minutes_pdf": "",
            "as_of": meeting["as_of"],
            "amended": "",
            "attachments": [],
        },
    ]
    (tmp_path / "content" / "meetings" / "2026-12-01.md").write_text(lib.dump_record(meeting), encoding="utf-8")
    for it in items:
        (tmp_path / "content" / "items" / f"{it['file']}.md").write_text(lib.dump_record(it), encoding="utf-8")

    res = um.apply_minutes_update(
        tmp_path,
        "2026-12-01",
        minutes_url=SAMPLE_MINUTES_URL,
        minutes_text=SAMPLE_MINUTES_TEXT,
        update_date="2026-12-08",
        as_of_stamp="2026-12-08T02:45:00-08:00",
        apply=True,
        write_votes=True,
    )
    assert any("added 2026-12-01 item 8.1" in n for n in res["vote_notes"])
    assert any("item 6.1 differs" in n and "left as is" in n for n in res["vote_notes"])

    with (tmp_path / "data" / "votes.csv").open(encoding="utf-8", newline="") as f:
        rows = {r["item_number"]: r for r in csv.DictReader(f)}
    # Existing 6.1 preserved untouched; new 8.1 derived with foley=absent
    assert rows["6.1"]["item_title"] == "Existing manual row"
    assert rows["6.1"]["foley"] == "yes"
    assert rows["8.1"]["foley"] == "absent"
    assert rows["8.1"]["mahan"] == "yes"
    assert rows["8.1"]["minutes_status"] == "clerk_draft"

    spot_path = tmp_path / "research" / "vote-checks" / "2026-12-01.md"
    assert spot_path.is_file()
    spot_text = spot_path.read_text(encoding="utf-8")
    assert "26-1251" in spot_text and "foley: absent" in spot_text
