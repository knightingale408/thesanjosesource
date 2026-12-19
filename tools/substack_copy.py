#!/usr/bin/env python3
"""Make paste-ready Substack and X copy for a brief, word for word from content/.

Usage:
    python3 tools/substack_copy.py 7                 # new post (no corrections list)
    python3 tools/substack_copy.py 4 --edit          # edit of a published post (keeps corrections)
    python3 tools/substack_copy.py 7 --prefix        # internal "Brief #N — " title (not for readers)
    python3 tools/substack_copy.py 7 --ack "Jay OK'd keeping the Dec. 15 time (chat, Dec. 18)"
    python3 tools/substack_copy.py 2026-12-21        # an unnumbered Update (content/update-<date>.md)

Substack holds nothing that may need updating later (Jay, Dec 17, 2026).
Published Substack posts can't be edited automatically, so a new post drops
the parts that go stale: top "Update, <date>:" notes, "How to weigh in",
"What happens next" and "Coming up". In their place one line sends readers
to the web page, which keeps deadlines, meeting times and outcomes current.
Any other deadline, clock time or status wording left in the body, title or
subtitle (dek) stops the script. Keeping it is Jay's exception: pass --ack with his
acknowledgment, and the copy page shows it.

Writes out/substack/brief-N.html (or update-<date>.html). Open it in a browser, select the article
body, copy, and paste into the Substack editor. Pasting rendered HTML keeps
bold labels with their punctuation ("Update, December 1, 2026:") and shows
"&" in links and code as "&". Retyping Markdown by hand dropped the comma
after bold labels and turned "&" into "&amp;" (Dec 8, 2026).

Nothing here posts or edits anything. A Substack edit is done only when
Update is clicked and the live post shows the change (AGENTS.md).
"""

from __future__ import annotations

import argparse
import html
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import build  # noqa: E402

WEB_BASE = "https://thesanjosesource.com"
OUT_DIR = ROOT / "out" / "substack"
X_LIMIT = 280
X_LINK_LENGTH = 23  # X counts every link as 23 characters.

_SECTION_RE = re.compile(r"\s*<section\b[^>]*>.*?</section>", re.S)

# Parts of a brief that change after the send (Jay, Dec 17, 2026).
VOLATILE_HEADINGS = ("What happens next", "Coming up")
_VOLATILE_PARA_RE = re.compile(
    r"\s*<p><strong>(?:Update, [^<]*|Correction, [^<]*|How to weigh in):</strong>.*?</p>",
    re.S,
)
# A speed bump, not a proof: wording that usually changes after the send.
_VOLATILE_TEXT_RE = re.compile(
    r"\b\d{1,2}(?::\d{2})?\s?[ap]\.m\.|\bdeadline|\beComment|\bcomments? (?:are )?(?:due|close)"
    r"|\bhas passed\b|\bnext week\b|\btomorrow\b|\bnot (?:yet )?(?:been )?posted\b"
    r"|\bwe have not confirmed\b|\bwe'll (?:preview|update|report)\b",
    re.I,
)


_UPDATE_SLUG_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def brief_url(brief: build.Brief | int) -> str:
    if isinstance(brief, int):
        return f"{WEB_BASE}/brief/{brief}/"
    return f"{WEB_BASE}{brief.public_path()}"


def load(which: int | str) -> build.Brief:
    """A brief by number (7 or "7") or an unnumbered Update by date ("2026-12-21")."""
    key = str(which).strip()
    if _UPDATE_SLUG_RE.match(key):
        for brief in build.discover_briefs():
            if brief.kind == "update" and brief.slug == key:
                return brief
        raise SystemExit(f"content/update-{key}.md not found")
    if not key.isdigit():
        raise SystemExit(f"Expected a brief number or an Update date (YYYY-MM-DD), got {which!r}")
    for brief in build.discover_briefs():
        if brief.kind == "brief" and brief.number == int(key):
            return brief
    raise SystemExit(f"content/brief-{key}.md not found")


def out_name(brief: build.Brief) -> str:
    return f"update-{brief.slug}.html" if brief.kind == "update" else f"brief-{brief.number}.html"


def substack_title(brief: build.Brief, *, prefix: bool = False) -> str:
    """Reader-facing title is the site headline (Jay, Dec 8: "Brief #" means nothing to readers)."""
    if prefix and brief.kind == "brief":
        return f"Brief #{brief.number} — {brief.title}"
    return brief.title


def body_html(brief: build.Brief, *, include_corrections: bool) -> str:
    """The site's own rendering of the brief, minus site-only wrappers."""
    # Not render_article_body: its decorate_correction_tags turns
    # "<strong>Update, December 1, 2026:</strong>" into a tag chip and a <time>,
    # which drops the comma when the page is copied (Dec 8, 2026).
    if brief.body_format == "html":
        body = brief.body_md.strip()
    else:
        body = build.markdown_body_to_html(brief.body_md)
    if not include_corrections:
        body = _SECTION_RE.sub(
            lambda m: "" if "Corrections and updates</h2>" in m.group(0) else m.group(0),
            body,
        )
    body = re.sub(r'\s(class|id|data-reveal|aria-labelledby|style)(="[^"]*")?', "", body)
    body = re.sub(r"<(/?)(section|aside)>", "", body)
    if not include_corrections:
        body = drop_volatile(body)
    return body.strip()


def drop_volatile(body: str) -> str:
    """Remove the parts of a new post that go stale after the send."""
    body = _VOLATILE_PARA_RE.sub("", body)
    for heading in VOLATILE_HEADINGS:
        body = re.sub(
            rf"\s*<h2>{re.escape(heading)}</h2>.*?(?=<h2>|\Z)", "\n", body, flags=re.S
        )
    return body


def volatile_hits(body: str) -> list[str]:
    """Sentences left in the body that may need updating later."""
    hits = []
    for block in re.findall(r"<(p|li|h[2-4])>(.*?)</\1>", body, re.S):
        text = visible_text(block[1]).strip()
        match = _VOLATILE_TEXT_RE.search(text)
        if match:
            hits.append(f'"{match.group(0)}" in: {text}')
    return hits


def header_hits(brief: build.Brief) -> list[str]:
    """The title and dek go out as the Substack title and subtitle and in the X post."""
    hits = []
    for label, text in (("title", brief.title), ("subtitle", brief.dek)):
        match = _VOLATILE_TEXT_RE.search(text or "")
        if match:
            hits.append(f'"{match.group(0)}" in the {label}: {text}')
    return hits


def x_post(brief: build.Brief) -> str:
    """Eyebrow, headline and dek from the front matter, then the link."""
    url = brief_url(brief)
    lead = f"{brief.eyebrow}: {brief.title}." if brief.eyebrow else f"{brief.title}."
    with_dek = f"{lead} {brief.dek}".strip()
    for text in (with_dek, lead):
        if len(text) + 1 + X_LINK_LENGTH <= X_LIMIT:
            return f"{text} {url}"
    raise SystemExit("Headline alone is over X's limit; shorten by hand.")


def x_length(post: str) -> int:
    return len(re.sub(r"https?://\S+", "x" * X_LINK_LENGTH, post))


def visible_text(fragment: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", fragment))


def render_page(
    brief: build.Brief, *, include_corrections: bool, prefix: bool, ack: str = ""
) -> str:
    title = substack_title(brief, prefix=prefix)
    url = brief_url(brief)
    post = x_post(brief)
    link = f'<a href="{html.escape(url)}">{html.escape(url)}</a>'
    noun = "update" if brief.kind == "update" else "brief"
    first_line = f"<p>This {noun} is also on the web, with every source linked: {link}</p>"
    last_line = (
        ""
        if include_corrections
        else "<p>Deadlines, meeting times, how to comment, the Council's vote and any "
        f"corrections are kept current on the web page: {link}</p>"
    )
    ack_line = f"<p><strong>Jay's exception:</strong> {html.escape(ack)}</p>" if ack else ""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Substack copy: {html.escape(title)}</title>
<style>body{{max-width:44rem;margin:2rem auto;font:17px/1.5 Georgia,serif}}
.meta{{font:14px/1.4 system-ui,sans-serif;background:#f4f1ea;padding:1rem;border-radius:6px}}
.meta code{{white-space:pre-wrap}}</style></head><body>
<div class="meta">
<p><strong>Title:</strong> {html.escape(title)}</p>
<p><strong>Subtitle:</strong> {html.escape(brief.dek)}</p>
<p><strong>X post</strong> ({x_length(post)} of {X_LIMIT}): <code>{html.escape(post)}</code></p>
<p>Copy everything below the line into the Substack editor. {"Edit: click Update, don't resend." if include_corrections else "New post."}
Then reload the live post and check the title and first note.</p>
{ack_line}
</div>
<hr>
<article>
{first_line}
{body_html(brief, include_corrections=include_corrections)}
{last_line}
<p>— J Gonzales</p>
</article>
</body></html>
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("number", help="brief number, or an Update's date (YYYY-MM-DD)")
    parser.add_argument("--edit", action="store_true", help="keep the corrections list (edit of a published post)")
    parser.add_argument("--prefix", action="store_true", help='add the internal "Brief #N — " (not for readers)')
    parser.add_argument(
        "--ack",
        default="",
        help="Jay's acknowledgment for keeping wording that may need updating later",
    )
    args = parser.parse_args(argv)
    brief = load(args.number)
    if not args.edit:
        hits = header_hits(brief) + volatile_hits(body_html(brief, include_corrections=False))
        if hits and not args.ack:
            print(
                "Stopped: this wording may need updating after the send, and published "
                "Substack posts aren't edited (AGENTS.md). Reword it, or ask Jay and "
                "pass --ack with his OK:",
                file=sys.stderr,
            )
            for hit in hits:
                print(f"  - {hit}", file=sys.stderr)
            return 2
    page = render_page(brief, include_corrections=args.edit, prefix=args.prefix, ack=args.ack)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / out_name(brief)
    out.write_text(page, encoding="utf-8")
    print(f"Wrote {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}")
    print(f"X post ({x_length(x_post(brief))} chars): {x_post(brief)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
