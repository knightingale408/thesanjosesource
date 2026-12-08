#!/usr/bin/env python3
"""Lint-locked shortener for City Council staff recommendation quotes.

Implements the final rule in docs/RECORD-SITE.md:

    Add a model last, and only as a shortener of the recommendation quote.
    Reject its output if it uses a verb the state does not allow, or a number
    that is not in the extract. If the lint is annoying, ship the quote.
    The quote is already non-politicized enough.

By default this module uses a deterministic, rule-based shortener (no API key
or network calls required). An optional Gemini model shortener can be enabled
explicitly with ``--use-model`` when ``GEMINI_API_KEY`` is set. Every shortened
candidate — whether deterministic or model-generated — must pass
``verify_shortened()``:

1. No numeric token (dollar amount, percentage, year, count, code) that is not
   already present in the item's recommendation or fiscal extract.
2. Zero neutrality-lint violations from ``scripts/lint_record_pages.py`` for
   the item's current ``state`` (disallowed outcome verbs when state is not
   ``Recorded``, hard-banned words/phrases, unquoted ``stakeholders``).
3. Single sentence, non-empty, and shorter than the original quote.

If any check fails, the shortener rejects the candidate and falls back to the
verbatim first sentence of the recommendation quote.

Usage:
    python3 scripts/shorten_recommendation.py --meeting 2026-12-01
    python3 scripts/shorten_recommendation.py --file 26-1186
    python3 scripts/shorten_recommendation.py --meeting 2026-12-01 --use-model
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))

import lint_record_pages  # noqa: E402
from record_lib import load_record  # noqa: E402
from select_brief import first_sentence, load_meeting_items, rank_picks  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
GEMINI_ENDPOINT = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)

# Numeric tokens: optional $, digits (with optional internal commas/decimal),
# optional unit/scale suffix (%, percent, million, billion, thousand, or M/B/K).
# Never captures trailing punctuation commas such as "2026, subject".
NUMERIC_TOKEN = re.compile(
    r"(?:\$\s*)?\d+(?:,\d+)*(?:\.\d+)?(?:\s*(?:%|percent\b|million\b|billion\b|thousand\b)|[MBK]\b)?",
    re.IGNORECASE,
)

# Common San José staff-memo preamble patterns.
_LEADING_MARKER = re.compile(r"^(?:\([a-z0-9]+\)|[a-z0-9]+\.)\s+", re.IGNORECASE)

_RESOLVE_AUTHORIZE = re.compile(
    r"^Adopt a resolution authorizing the "
    r"(?P<officer>City Manager|City Attorney|City Clerk|Housing Director|Director of [A-Z][^,;:.]+?)"
    r"(?:,?\s+or\s+(?:his|her|their)\s+designee,?)?"
    r"\s+to:?\s*(?:\([a-z0-9]+\)\s*)?",
    re.IGNORECASE,
)

_NEGOTIATE_AND_EXECUTE = re.compile(r"\bnegotiate and execute\b", re.IGNORECASE)

_BOILERPLATE_CLAUSES: tuple[tuple[re.Pattern[str], str], ...] = (
    # HQ parentheticals such as "(Fairfield, California)" or "(Ottawa, ON, Canada)"
    (
        re.compile(
            r"\s*\([A-Z][A-Za-z.\s]+,\s*(?:California|CA|[A-Z]{2}(?:,\s*Canada)?)\)"
        ),
        "",
    ),
    # Standard appropriation disclaimer
    (
        re.compile(
            r",?\s*(?:and\s+)?subject to the (?:annual )?appropriation of funds\b",
            re.IGNORECASE,
        ),
        "",
    ),
    # Boilerplate non-material modifications + City Attorney consultation
    (
        re.compile(
            r",?\s*with any non-material modifications[^,;.]*(?:,\s*as appropriate,?)?(?:\s*in consultation with the City Attorney)?",
            re.IGNORECASE,
        ),
        "",
    ),
    (
        re.compile(
            r",?\s*or as may be adjusted to align with [^,;.]*",
            re.IGNORECASE,
        ),
        "",
    ),
    # Verbose compensation phrasing (keeps exact dollar figure intact)
    (
        re.compile(
            r"\bfor a (?:revised )?(?:total )?(?:maximum )?(?:amount of )?compensation not[\s-]+to[\s-]+exceed\b",
            re.IGNORECASE,
        ),
        "for a total not to exceed",
    ),
    (
        re.compile(
            r"\bincrease the (?:amount of )?maximum compensation\b",
            re.IGNORECASE,
        ),
        "increase maximum compensation",
    ),
    (
        re.compile(
            r"\bincrease the amount of compensation\b",
            re.IGNORECASE,
        ),
        "increase compensation",
    ),
)

_TRAILING_CONJUNCTION = re.compile(r"\s*;\s*(?:and|or)?\s*$")


@dataclass(frozen=True)
class ShortenResult:
    """Outcome of attempting to shorten an item's recommendation quote."""

    text: str
    mode: str  # "deterministic", "model", or "quote_fallback"
    original: str
    reasons: tuple[str, ...] = field(default_factory=tuple)

    @property
    def shortened(self) -> bool:
        return self.mode != "quote_fallback"


def normalize_numeric_token(token: str) -> str:
    """Normalize whitespace and casing inside a numeric token for exact lookup."""
    compact = re.sub(r"\s+", " ", token.strip()).lower()
    compact = re.sub(r"^\$\s+", "$", compact)
    compact = re.sub(r"\s+%$", "%", compact)
    return compact


def extract_numeric_tokens(text: str) -> set[str]:
    """Return normalized numeric tokens found in ``text``."""
    return {normalize_numeric_token(m.group(0)) for m in NUMERIC_TOKEN.finditer(text or "")}


def verify_shortened(
    candidate: str,
    *,
    source_recommendation: str,
    source_fiscal: str = "",
    state: str = "Outcome not posted",
    max_chars: int | None = None,
) -> list[str]:
    """Validate a shortened recommendation against hard factual and neutrality gates.

    Returns a list of rejection reasons. An empty list means the candidate passed.
    """
    problems: list[str] = []
    cleaned = (candidate or "").strip()
    if not cleaned:
        return ["candidate is empty"]

    if "\n" in cleaned or "\r" in cleaned:
        problems.append("candidate must be a single line")

    if not re.search(r"[.!?]$", cleaned):
        problems.append("candidate must end with sentence punctuation")

    original = first_sentence(source_recommendation)
    if original and len(cleaned) >= len(original):
        problems.append(
            f"candidate is not shorter than original quote ({len(cleaned)} >= {len(original)} chars)"
        )

    if max_chars is not None and len(cleaned) > max_chars:
        problems.append(f"candidate exceeds max_chars ({len(cleaned)} > {max_chars})")

    # Gate 1: every numeric token in the candidate must appear in the extract.
    source_extract = "\n".join(part for part in (source_recommendation, source_fiscal) if part)
    allowed_numbers = extract_numeric_tokens(source_extract)
    candidate_numbers = extract_numeric_tokens(cleaned)
    extra_numbers = sorted(candidate_numbers - allowed_numbers)
    for num in extra_numbers:
        problems.append(f"number not in extract: {num}")

    # Gate 2: neutrality lint from scripts/lint_record_pages.py for this item's state.
    fake_html = (
        f'<body data-state="{html.escape(state, quote=True)}">'
        f"<p>{html.escape(cleaned)}</p>"
        f"</body>"
    )
    problems.extend(lint_record_pages.lint_html(fake_html))

    return problems


def _lowercase_leading_verb(text: str) -> str:
    """Lowercase an uppercase verb that followed a colon list item (e.g. 'Negotiate')."""
    match = re.match(r"^([A-Z][a-z]+)\b", text)
    if not match:
        return text
    word = match.group(1)
    # Keep proper nouns / acronyms uppercase; lowercase common imperative verbs.
    if word.lower() in {
        "adopt",
        "amend",
        "approve",
        "authorize",
        "award",
        "conduct",
        "direct",
        "enter",
        "execute",
        "increase",
        "negotiate",
        "set",
        "waive",
    }:
        return word.lower() + text[len(word) :]
    return text


def shorten_deterministic(recommendation: str) -> str:
    """Compress boilerplate from a San José recommendation quote without inventing facts."""
    sentence = first_sentence(recommendation)
    if not sentence:
        return ""

    text = _LEADING_MARKER.sub("", sentence).strip()

    match = _RESOLVE_AUTHORIZE.match(text)
    if match:
        officer = match.group("officer").strip()
        rest = _lowercase_leading_verb(text[match.end() :].strip())
        text = f"Authorize the {officer} to {rest}"

    text = _NEGOTIATE_AND_EXECUTE.sub("execute", text)

    for pattern, repl in _BOILERPLATE_CLAUSES:
        text = pattern.sub(repl, text)

    text = _TRAILING_CONJUNCTION.sub(".", text)
    text = re.sub(r"\s+([,.;:])", r"\1", text)
    text = re.sub(r",\s*,+", ",", text)
    text = re.sub(r",\s*\.", ".", text)
    text = re.sub(r"\s{2,}", " ", text).strip()

    if text and text[0].islower():
        text = text[0].upper() + text[1:]
    if text and not re.search(r"[.!?]$", text):
        text += "."
    return text


def shorten_with_gemini(
    recommendation: str,
    *,
    fiscal: str = "",
    state: str = "Outcome not posted",
    model: str = DEFAULT_GEMINI_MODEL,
    api_key: str | None = None,
    max_chars: int = 220,
    timeout: int = 30,
) -> str:
    """Call Gemini strictly as a quote shortener. Caller must still run verify_shortened()."""
    key = api_key if api_key is not None else os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise RuntimeError("GEMINI_API_KEY is not set")

    forbidden_verbs = (
        ", ".join(lint_record_pages.RECORDED_ONLY_VERBS)
        if state != lint_record_pages.STATE_RECORDED
        else "(none beyond factual accuracy)"
    )
    banned_words = ", ".join(
        list(lint_record_pages.HARD_BAN_WORDS)
        + list(lint_record_pages.HARD_BAN_PHRASES)
        + ["stakeholders"]
    )
    prompt = (
        "Shorten the following San José City Council staff recommendation into ONE "
        f"plain-English sentence of at most {max_chars} characters.\n"
        "Hard rules:\n"
        "- Do not add any number, dollar figure, percentage, or date not verbatim in the source.\n"
        "- Do not compute new totals or round numbers (keep exact figures like $2,227,950).\n"
        f"- Record state is '{state}'. Do NOT use these verbs: {forbidden_verbs}.\n"
        f"- Never use these banned words/phrases: {banned_words}.\n"
        "- Return ONLY the single shortened sentence with no quotes or preamble.\n\n"
        f"Recommendation:\n{recommendation}\n"
    )
    if fiscal:
        prompt += f"\nFiscal extract (reference only):\n{fiscal}\n"

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.0, "maxOutputTokens": 180},
    }
    url = GEMINI_ENDPOINT.format(model=model)
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": key,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Gemini request failed: {exc}") from exc

    candidates = data.get("candidates") or []
    parts = (candidates[0].get("content") or {}).get("parts") or [] if candidates else []
    text = "".join(str(p.get("text") or "") for p in parts).strip()
    # Collapse accidental whitespace/quotes around model output.
    text = " ".join(text.split()).strip("\"'“”")
    return text


def shorten_item(
    record: dict,
    *,
    use_model: bool = False,
    model_fn: Callable[..., str] | None = None,
    max_chars: int | None = None,
) -> ShortenResult:
    """Shorten a record item's recommendation under the lint & number gate.

    Falls back cleanly to the verbatim first sentence of the recommendation
    whenever a shortened candidate is rejected.
    """
    recommendation = str(record.get("recommendation") or "")
    fiscal = str(record.get("fiscal") or "")
    state = str(record.get("state") or "Outcome not posted")
    original = first_sentence(recommendation)
    if not original:
        return ShortenResult(
            text=str(record.get("title") or ""),
            mode="quote_fallback",
            original="",
            reasons=("no recommendation quote available",),
        )

    rejection_notes: list[str] = []

    if use_model:
        caller = model_fn or shorten_with_gemini
        try:
            model_candidate = caller(
                recommendation,
                fiscal=fiscal,
                state=state,
                max_chars=max_chars or 220,
            )
            problems = verify_shortened(
                model_candidate,
                source_recommendation=recommendation,
                source_fiscal=fiscal,
                state=state,
                max_chars=max_chars,
            )
            if not problems:
                return ShortenResult(
                    text=model_candidate.strip(),
                    mode="model",
                    original=original,
                )
            rejection_notes.extend(f"model rejected: {p}" for p in problems)
        except Exception as exc:  # noqa: BLE001 - intentional fallback to deterministic/quote
            rejection_notes.append(f"model unavailable: {exc}")

    det_candidate = shorten_deterministic(recommendation)
    det_problems = verify_shortened(
        det_candidate,
        source_recommendation=recommendation,
        source_fiscal=fiscal,
        state=state,
        max_chars=max_chars,
    )
    if not det_problems:
        return ShortenResult(
            text=det_candidate,
            mode="deterministic",
            original=original,
            reasons=tuple(rejection_notes),
        )

    rejection_notes.extend(f"deterministic rejected: {p}" for p in det_problems)
    return ShortenResult(
        text=original,
        mode="quote_fallback",
        original=original,
        reasons=tuple(rejection_notes),
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--meeting", help="Meeting date YYYY-MM-DD (runs on ranked brief picks).")
    parser.add_argument("--file", dest="file_number", help="Single item file number (e.g. 26-1186).")
    parser.add_argument(
        "--use-model",
        action="store_true",
        help="Attempt Gemini shortening first (requires GEMINI_API_KEY); still lint-locked.",
    )
    parser.add_argument(
        "--max-chars",
        type=int,
        default=None,
        help="Optional hard character ceiling for shortened sentences.",
    )
    args = parser.parse_args(argv)

    records: list[dict] = []
    if args.file_number:
        path = ROOT / "content" / "items" / f"{args.file_number}.md"
        if not path.is_file():
            print(f"Item not found: {path}", file=sys.stderr)
            return 1
        records = [load_record(path.read_text(encoding="utf-8"))]
    elif args.meeting:
        all_records = load_meeting_items(ROOT, args.meeting)
        slate, _ = rank_picks(all_records)
        picked_files = {row["file"] for row in slate}
        records = [r for r in all_records if str(r.get("file") or "") in picked_files]
    else:
        parser.error("Pass either --meeting YYYY-MM-DD or --file FILE_NUMBER.")

    for record in records:
        res = shorten_item(record, use_model=args.use_model, max_chars=args.max_chars)
        tag = res.mode
        delta = len(res.original) - len(res.text)
        print(f"File {record.get('file')} [{record.get('state')}] ({tag}, -{delta} chars)")
        print(f"  {res.text}")
        if res.reasons:
            print(f"  notes: {'; '.join(res.reasons)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
