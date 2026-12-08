#!/usr/bin/env python3
"""Make paste-ready Substack and X copy for a brief, word for word from content/.

Usage:
    python3 tools/substack_copy.py 7                 # new post (no corrections list)
    python3 tools/substack_copy.py 4 --edit          # edit of a published post (keeps corrections)
    python3 tools/substack_copy.py 7 --prefix        # internal "Brief #N — " title (not for readers)

Writes out/substack/brief-N.html. Open it in a browser, select the article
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

WEB_BASE = "https://www.thesanjosesource.com"
OUT_DIR = ROOT / "out" / "substack"
X_LIMIT = 280
X_LINK_LENGTH = 23  # X counts every link as 23 characters.

_SECTION_RE = re.compile(r"\s*<section\b[^>]*>.*?</section>", re.S)


def brief_url(number: int) -> str:
    return f"{WEB_BASE}/brief/{number}/"


def load(number: int) -> build.Brief:
    for brief in build.discover_briefs():
        if brief.kind == "brief" and brief.number == number:
            return brief
    raise SystemExit(f"content/brief-{number}.md not found")


def substack_title(brief: build.Brief, *, prefix: bool = False) -> str:
    """Reader-facing title is the site headline (Jay, Dec 8: "Brief #" means nothing to readers)."""
    return f"Brief #{brief.number} — {brief.title}" if prefix else brief.title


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
    return body.strip()


def x_post(brief: build.Brief) -> str:
    """Eyebrow, headline and dek from the front matter, then the link."""
    url = brief_url(brief.number)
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


def render_page(brief: build.Brief, *, include_corrections: bool, prefix: bool) -> str:
    title = substack_title(brief, prefix=prefix)
    url = brief_url(brief.number)
    post = x_post(brief)
    first_line = (
        f'<p>This brief is also on the web, with every source linked: '
        f'<a href="{html.escape(url)}">{html.escape(url)}</a></p>'
    )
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
</div>
<hr>
<article>
{first_line}
{body_html(brief, include_corrections=include_corrections)}
<p>— J Gonzales</p>
</article>
</body></html>
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("number", type=int)
    parser.add_argument("--edit", action="store_true", help="keep the corrections list (edit of a published post)")
    parser.add_argument("--prefix", action="store_true", help='add the internal "Brief #N — " (not for readers)')
    args = parser.parse_args(argv)
    brief = load(args.number)
    page = render_page(brief, include_corrections=args.edit, prefix=args.prefix)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"brief-{args.number}.html"
    out.write_text(page, encoding="utf-8")
    print(f"Wrote {out.relative_to(ROOT)}")
    print(f"X post ({x_length(x_post(brief))} chars): {x_post(brief)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
