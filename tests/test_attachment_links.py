"""Attachment links on record pages use website View.ashx?M=F&ID=...&GUID=... URLs."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

spec = importlib.util.spec_from_file_location(
    "pull_legistar", ROOT / "scripts" / "pull_legistar.py"
)
pull = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pull)


def test_parse_website_attachments_extracts_view_ashx_links():
    sample_html = """
    <td>
      <a href="View.ashx?M=F&amp;ID=16117922&amp;GUID=D70AD159-47B9-4633-9ECC-EC5CADC3105F">Memorandum</a>
      <a href="View.ashx?M=F&amp;ID=16116814&amp;GUID=DE4AD078-5AA9-4238-A026-A1CF8B72810B">Ordinance (2) Allied Waste</a>
      <a href="View.ashx?M=M&amp;ID=1427102&amp;GUID=37A5F823-E6C9-4107-A62A-D0C631E299B3">Minutes</a>
      <a href="View.ashx?M=F&amp;ID=999">Missing GUID</a>
    </td>
    """
    parsed = pull.parse_website_attachments(sample_html)
    assert parsed == [
        {
            "name": "Memorandum",
            "url": "https://sanjose.legistar.com/View.ashx?M=F&ID=16117922&GUID=D70AD159-47B9-4633-9ECC-EC5CADC3105F",
        },
        {
            "name": "Ordinance (2) Allied Waste",
            "url": "https://sanjose.legistar.com/View.ashx?M=F&ID=16116814&GUID=DE4AD078-5AA9-4238-A026-A1CF8B72810B",
        },
    ]


def test_public_attachments_replaces_granicus_urls_and_keeps_external_links():
    api_rows = [
        {
            "MatterAttachmentName": "Memorandum",
            "MatterAttachmentHyperlink": "https://legistar.granicus.com/sanjose/attachments/aaa.pdf",
            "MatterAttachmentSort": 1,
        },
        {
            "MatterAttachmentName": "Letters from the Public",
            "MatterAttachmentHyperlink": "https://legistar.granicus.com/sanjose/attachments/bbb.pdf",
            "MatterAttachmentSort": 2,
        },
        {
            "MatterAttachmentName": "Letters from the Public",
            "MatterAttachmentHyperlink": "https://legistar.granicus.com/sanjose/attachments/ccc.pdf",
            "MatterAttachmentSort": 3,
        },
        {
            "MatterAttachmentName": "External Portal",
            "MatterAttachmentHyperlink": "https://www.sanjoseca.gov/example",
            "MatterAttachmentSort": 4,
        },
    ]
    web_links = [
        {
            "name": "Memorandum",
            "url": "https://sanjose.legistar.com/View.ashx?M=F&ID=100&GUID=11111111-1111-1111-1111-111111111111",
        },
        {
            "name": "Letters from the Public",
            "url": "https://sanjose.legistar.com/View.ashx?M=F&ID=101&GUID=22222222-2222-2222-2222-222222222222",
        },
        {
            "name": "Letters from the Public",
            "url": "https://sanjose.legistar.com/View.ashx?M=F&ID=102&GUID=33333333-3333-3333-3333-333333333333",
        },
    ]
    result = pull.public_attachments(api_rows, web_links)
    assert result == [
        {
            "name": "Memorandum",
            "url": "https://sanjose.legistar.com/View.ashx?M=F&ID=100&GUID=11111111-1111-1111-1111-111111111111",
        },
        {
            "name": "Letters from the Public",
            "url": "https://sanjose.legistar.com/View.ashx?M=F&ID=101&GUID=22222222-2222-2222-2222-222222222222",
        },
        {
            "name": "Letters from the Public",
            "url": "https://sanjose.legistar.com/View.ashx?M=F&ID=102&GUID=33333333-3333-3333-3333-333333333333",
        },
        {
            "name": "External Portal",
            "url": "https://www.sanjoseca.gov/example",
        },
    ]


def test_record_item_pages_have_no_granicus_attachment_links():
    for path in sorted((ROOT / "content" / "items").glob("*.md")):
        assert "legistar.granicus.com/sanjose/attachments/" not in path.read_text(encoding="utf-8"), path
    for path in sorted((ROOT / "items").glob("*/index.html")):
        assert "legistar.granicus.com/sanjose/attachments/" not in path.read_text(encoding="utf-8"), path
