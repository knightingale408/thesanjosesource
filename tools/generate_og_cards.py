#!/usr/bin/env python3
"""Generate per-brief Open Graph / Twitter card images (1200x630).

Usage:
  python3 tools/generate_og_cards.py
  python3 tools/generate_og_cards.py --brief 4

Each card shows The San Jose Source branding, the brief headline, and one
verified figure taken from that brief's existing front matter or title.
Figures are never invented: an optional ``og_stat`` front-matter value must
appear verbatim in the brief's title, description, dek, or body; otherwise
the script pulls dollar or percent figures already present in the title.

Output: assets/og/brief-N.jpg (JPEG). Does not overwrite assets/og.jpg.
Requires Pillow (``pip install pillow``).
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import build  # noqa: E402

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError as exc:  # pragma: no cover - CI installs Pillow
    raise SystemExit(
        "Pillow is required. Install with: python3 -m pip install pillow"
    ) from exc

OUT_DIR = ROOT / "assets" / "og"
WIDTH = 1200
HEIGHT = 630
BAY_DEEP = (8, 54, 64)
BAY = (15, 76, 92)
BAY_BRIGHT = (31, 122, 140)
GOLD = (224, 161, 26)
PAPER = (247, 249, 250)
INK = (12, 20, 25)
MUTED = (200, 214, 220)

TITLE_FIGURE_RE = re.compile(
    r"\$\d[\d,]*(?:\.\d+)?"
    r"(?:\s*(?:million|billion)\b|\s*M\b|\s*B\b)?"
    r"(?:\s+per\s+[A-Za-z]+)?"
    r"|\d+(?:\.\d+)?%",
    re.IGNORECASE,
)
HTML_TAG_RE = re.compile(r"<[^>]+>")
FONT_CANDIDATES = [
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"),
]


def plain_text(brief: build.Brief) -> str:
    """All source text used to verify that og_stat is not fabricated."""
    parts = [brief.title, brief.description, brief.dek, brief.body_md]
    blob = "\n".join(parts)
    return HTML_TAG_RE.sub(" ", blob)


def resolve_stat(brief: build.Brief) -> str:
    """Return the card's key figure, taken only from existing brief text."""
    og_stat = getattr(brief, "og_stat", "") or ""
    if og_stat:
        if og_stat not in plain_text(brief):
            raise ValueError(
                f"{brief.path.name}: og_stat {og_stat!r} was not found in the "
                "brief title, description, dek, or body. Use wording already "
                "in the brief; do not invent figures."
            )
        return og_stat
    figures = TITLE_FIGURE_RE.findall(brief.title)
    if not figures:
        raise ValueError(
            f"{brief.path.name}: no og_stat and no dollar/percent figure in "
            "the title. Add an og_stat front-matter line copied from the brief."
        )
    # Keep title wording for multi-figure headlines (e.g. $6.9M and $5.7M).
    if len(figures) == 1:
        return figures[0].strip()
    return " · ".join(f.strip() for f in figures)


def load_font(size: int, *, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    names = FONT_CANDIDATES if bold else list(reversed(FONT_CANDIDATES))
    for path in names:
        if path.is_file():
            try:
                return ImageFont.truetype(str(path), size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def wrap_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
    max_width: int,
    *,
    max_lines: int,
) -> list[str]:
    words = text.split()
    if not words:
        return []
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        trial = f"{current} {word}"
        if draw.textlength(trial, font=font) <= max_width:
            current = trial
        else:
            lines.append(current)
            current = word
            if len(lines) >= max_lines:
                break
    if len(lines) < max_lines:
        lines.append(current)
    elif current:
        # Truncate the last accepted line with an ellipsis when overflow remains.
        last = lines[-1]
        while last and draw.textlength(last + "…", font=font) > max_width:
            last = last[:-1]
        lines[-1] = (last.rstrip(" ,;:") + "…") if last else "…"
    return lines


def card_path(brief: build.Brief) -> Path:
    return OUT_DIR / f"brief-{brief.number}.jpg"


def draw_card(brief: build.Brief, stat: str) -> Image.Image:
    img = Image.new("RGB", (WIDTH, HEIGHT), BAY_DEEP)
    draw = ImageDraw.Draw(img)

    # Soft bay wash + gold edge, matching site bay/gold language.
    for y in range(HEIGHT):
        t = y / (HEIGHT - 1)
        r = int(BAY_DEEP[0] + (BAY[0] - BAY_DEEP[0]) * t * 0.55)
        g = int(BAY_DEEP[1] + (BAY_BRIGHT[1] - BAY_DEEP[1]) * t * 0.35)
        b = int(BAY_DEEP[2] + (BAY_BRIGHT[2] - BAY_DEEP[2]) * t * 0.4)
        draw.line([(0, y), (WIDTH, y)], fill=(r, g, b))
    draw.rectangle((0, 0, 14, HEIGHT), fill=GOLD)
    draw.rectangle((0, HEIGHT - 10, WIDTH, HEIGHT), fill=GOLD)

    brand_font = load_font(36, bold=True)
    label_font = load_font(28, bold=True)
    title_font = load_font(52, bold=True)
    stat_font = load_font(44, bold=True)
    foot_font = load_font(26, bold=False)

    left = 72
    right = WIDTH - 72
    max_w = right - left

    draw.text((left, 48), "The San Jose Source", font=brand_font, fill=PAPER)
    draw.text(
        (left, 100),
        f"Brief #{brief.number}  ·  {brief.default_eyebrow()}",
        font=label_font,
        fill=GOLD,
    )

    title_lines = wrap_text(draw, brief.title, title_font, max_w, max_lines=3)
    y = 168
    for line in title_lines:
        draw.text((left, y), line, font=title_font, fill=PAPER)
        y += 62

    y += 18
    draw.rectangle((left, y, left + 72, y + 5), fill=GOLD)
    y += 28

    stat_lines = wrap_text(draw, stat, stat_font, max_w, max_lines=2)
    for line in stat_lines:
        draw.text((left, y), line, font=stat_font, fill=GOLD)
        y += 54

    draw.text((left, HEIGHT - 78), "J Gonzales", font=foot_font, fill=MUTED)
    site = "thesanjosesource.com"
    site_w = draw.textlength(site, font=foot_font)
    draw.text((right - site_w, HEIGHT - 78), site, font=foot_font, fill=MUTED)
    return img


def generate_one(brief: build.Brief) -> Path:
    if brief.kind != "brief":
        raise ValueError("OG cards are only generated for numbered briefs")
    stat = resolve_stat(brief)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = card_path(brief)
    image = draw_card(brief, stat)
    image.save(path, format="JPEG", quality=90, optimize=True)
    return path


def generate_all(*, only: int | None = None) -> list[Path]:
    briefs = [b for b in build.discover_briefs() if b.kind == "brief"]
    if only is not None:
        briefs = [b for b in briefs if b.number == only]
        if not briefs:
            raise SystemExit(f"No brief-{only}.md found")
    written: list[Path] = []
    for brief in briefs:
        path = generate_one(brief)
        written.append(path)
        print(f"Wrote {path.relative_to(ROOT)} ({path.stat().st_size} bytes)")
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--brief", type=int, help="Generate only brief N")
    args = parser.parse_args()
    generate_all(only=args.brief)


if __name__ == "__main__":
    main()
