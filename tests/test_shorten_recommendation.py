"""Tests for the lint-locked recommendation quote shortener (Step 6+)."""

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


shortener = _load("shorten_recommendation", "scripts/shorten_recommendation.py")
select_brief = _load("select_brief", "scripts/select_brief.py")


def test_verify_rejects_invented_numbers_and_rounded_totals():
    rec = (
        "Adopt a resolution authorizing the City Manager or her designee to negotiate "
        "and execute an agreement with Acme Corp. for a total maximum compensation not "
        "to exceed $2,227,950, subject to the appropriation of funds."
    )
    # Exact number passes
    ok = shortener.verify_shortened(
        "Authorize the City Manager to execute an agreement with Acme Corp. for up to $2,227,950.",
        source_recommendation=rec,
        state="Outcome not posted",
    )
    assert ok == []

    # Invented / rounded dollar figure is rejected
    rounded = shortener.verify_shortened(
        "Authorize the City Manager to execute an agreement with Acme Corp. for $2.2M.",
        source_recommendation=rec,
        state="Outcome not posted",
    )
    assert any("number not in extract: $2.2m" in msg for msg in rounded)

    # Invented percentage or year is rejected
    invented_pct = shortener.verify_shortened(
        "Authorize the City Manager to execute an agreement with Acme Corp. for $2,227,950 (15% increase).",
        source_recommendation=rec,
        state="Outcome not posted",
    )
    assert any("number not in extract: 15%" in msg for msg in invented_pct)


def test_verify_allows_numbers_present_in_fiscal_extract():
    rec = (
        "Adopt a resolution authorizing the City Manager or her designee to negotiate "
        "and execute a master consultant agreement with Example Engineers for wastewater work."
    )
    fiscal = "Total contract cost is $11,248,000 through 2030."
    problems = shortener.verify_shortened(
        "Authorize the City Manager to execute a $11,248,000 agreement with Example Engineers through 2030.",
        source_recommendation=rec,
        source_fiscal=fiscal,
        state="Agenda only",
    )
    assert problems == []


def test_verify_rejects_outcome_verbs_unless_state_is_recorded():
    rec = (
        "Adopt a resolution authorizing the Housing Director, or his designee, to "
        "negotiate and execute a $1,000,000 grant agreement with Sacred Heart."
    )
    candidate = "Council approved a $1,000,000 grant agreement with Sacred Heart."

    # Rejected on Agenda only and Outcome not posted
    for state in ("Agenda only", "Outcome not posted"):
        problems = shortener.verify_shortened(
            candidate,
            source_recommendation=rec,
            state=state,
        )
        assert any("outcome verb 'approved'" in p for p in problems), (state, problems)

    # Allowed when Recorded
    recorded = shortener.verify_shortened(
        candidate,
        source_recommendation=rec,
        state="Recorded",
    )
    assert recorded == []


def test_verify_rejects_banned_words_phrases_and_unquoted_stakeholders():
    rec = (
        "Adopt a resolution authorizing the City Manager or her designee to execute a "
        "contract with Example Corp. for $500,000 to maintain parks across San José."
    )
    bad_cases = [
        ("Authorize a bold $500,000 contract with Example Corp.", "banned word: bold"),
        ("Authorize a $500,000 contract for the community with Example Corp.", "banned phrase: the community"),
        ("Authorize a $500,000 contract; why it matters for parks.", "banned phrase: why it matters"),
        ("Authorize a $500,000 contract with stakeholders at Example Corp.", "banned word: stakeholders"),
    ]
    for candidate, expected in bad_cases:
        problems = shortener.verify_shortened(
            candidate,
            source_recommendation=rec,
            state="Recorded",
        )
        assert any(expected in p for p in problems), (candidate, problems)


def test_model_rejection_falls_back_cleanly_to_deterministic_or_quote():
    record = {
        "file": "26-9999",
        "state": "Outcome not posted",
        "recommendation": (
            "(a) Adopt a resolution authorizing the City Manager or her designee to "
            "negotiate and execute an amendment with Acme Corp. (Fairfield, California) "
            "for $400,000, subject to the appropriation of funds; and"
        ),
        "fiscal": "",
    }

    # Bad model invents a rounded figure and claims Council approved it
    def bad_model(*_args, **_kwargs):
        return "Council approved a bold $500,000 deal with Acme Corp."

    res = shortener.shorten_item(record, use_model=True, model_fn=bad_model)
    assert res.mode == "deterministic"
    assert "$400,000" in res.text
    assert "$500,000" not in res.text
    assert "approved" not in res.text.lower()
    assert any("model rejected:" in r for r in res.reasons)

    # Good model output passes verification and is used directly
    def good_model(*_args, **_kwargs):
        return "Authorize the City Manager to execute a $400,000 amendment with Acme Corp."

    res_good = shortener.shorten_item(record, use_model=True, model_fn=good_model)
    assert res_good.mode == "model"
    assert res_good.text == "Authorize the City Manager to execute a $400,000 amendment with Acme Corp."


def test_lint_rejection_on_deterministic_candidate_ships_verbatim_quote():
    # Recommendation text itself contains "amended" while state is Outcome not posted.
    # Deterministic candidate keeps "amended", lint rejects it, so we ship the verbatim quote.
    record = {
        "file": "26-9998",
        "state": "Outcome not posted",
        "recommendation": (
            "(a) Adopt a resolution authorizing the City Manager or her designee to execute "
            "the amended lease with Harbor LLC for $125,000, subject to the appropriation of funds."
        ),
        "fiscal": "",
    }
    res = shortener.shorten_item(record)
    assert res.mode == "quote_fallback"
    assert res.shortened is False
    assert res.text == select_brief.first_sentence(record["recommendation"])
    assert any("outcome verb 'amended'" in r for r in res.reasons)


def test_deterministic_shortener_and_select_brief_integration_on_real_items():
    records = select_brief.load_meeting_items(ROOT, "2026-12-01")
    slate, _ = select_brief.rank_picks(records)
    by_file = {str(r.get("file") or ""): r for r in records}

    # All 2026-12-01 picked items must pass verification or cleanly fall back to quote
    shortened_count = 0
    for row in slate:
        rec = by_file[row["file"]]
        res = shortener.shorten_item(rec)
        assert res.text
        if res.shortened:
            shortened_count += 1
            assert len(res.text) < len(res.original)
            assert shortener.verify_shortened(
                res.text,
                source_recommendation=str(rec.get("recommendation") or ""),
                source_fiscal=str(rec.get("fiscal") or ""),
                state=str(rec.get("state") or "Outcome not posted"),
            ) == []
    assert shortened_count >= 5

    # select_brief.render_brief(..., shorten=True) embeds shortened lines cleanly
    md_default = select_brief.render_brief(records, meeting="2026-12-01", published="2026-12-06")
    md_short = select_brief.render_brief(
        records, meeting="2026-12-01", published="2026-12-06", shorten=True
    )
    assert len(md_short) < len(md_default)
    assert "File 26-1248" in md_short
    assert "$89,500,000" in md_short
