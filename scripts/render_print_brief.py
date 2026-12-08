#!/usr/bin/env python3
"""Big Vote 1-Page Print Edition generator (verbatim brief copy + SVG QR code).

Turns any published `content/brief-N.md` into a print-ready 1-page US Letter
HTML flyer (and optional PDF via headless Chrome) using the exact published
brief text — zero paraphrasing, zero second voice — paired with a scannable
ISO/IEC 18004 SVG QR code pointing to `https://thesanjosesource.com/brief/N/`.

Standard library only (includes a minimal ISO/IEC 18004 Byte-mode EC-L QR
encoder supporting URLs up to 106 bytes).

Usage:
    python3 scripts/render_print_brief.py --brief 7 --out print-brief-7.html
    python3 scripts/render_print_brief.py --brief 7 --pdf brief-7-print.pdf
"""

from __future__ import annotations

import argparse
import html
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://thesanjosesource.com"

# ---------------------------------------------------------------- Minimal ISO/IEC 18004 QR Code (EC Level L, V1-V5)

# (version, size, data_codewords, ec_codewords, alignment_centers)
_QR_SPECS: tuple[tuple[int, int, int, int, tuple[int, ...]], ...] = (
    (1, 21, 19, 7, ()),
    (2, 25, 34, 10, (6, 18)),
    (3, 29, 55, 15, (6, 22)),
    (4, 33, 80, 20, (6, 26)),
    (5, 37, 108, 26, (6, 30)),
)


def _gf_init() -> tuple[list[int], list[int]]:
    exp = [0] * 512
    log = [0] * 256
    x = 1
    for i in range(255):
        exp[i] = x
        log[x] = i
        x <<= 1
        if x & 0x100:
            x ^= 0x11D
    for i in range(255, 512):
        exp[i] = exp[i - 255]
    return exp, log


_GF_EXP, _GF_LOG = _gf_init()


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_generator(degree: int) -> list[int]:
    poly = [1]
    for i in range(degree):
        factor = [1, _GF_EXP[i]]
        nxt = [0] * (len(poly) + 1)
        for j, c in enumerate(poly):
            nxt[j] ^= _gf_mul(c, factor[0])
            nxt[j + 1] ^= _gf_mul(c, factor[1])
        poly = nxt
    return poly


def _rs_remainder(data: list[int], ec_len: int) -> list[int]:
    gen = _rs_generator(ec_len)
    buf = list(data) + [0] * ec_len
    for i in range(len(data)):
        coef = buf[i]
        if coef != 0:
            for j in range(len(gen)):
                buf[i + j] ^= _gf_mul(gen[j], coef)
    return buf[len(data) :]


def qr_format_bits(ec_bits: int = 0b01, mask: int = 0) -> int:
    """Compute 15-bit BCH(15,5) format information masked with 0x5412 (EC-L=01)."""
    data = (ec_bits << 3) | mask
    rem = data << 10
    for i in range(4, -1, -1):
        if rem & (1 << (i + 10)):
            rem ^= 0x537 << i
    return ((data << 10) | rem) ^ 0x5412


def qr_matrix(text: str) -> list[list[bool]]:
    """Encode `text` (UTF-8, up to 106 bytes) into an ISO/IEC 18004 QR matrix (EC-L, Mask 0)."""
    payload = text.encode("utf-8")
    chosen = None
    for spec in _QR_SPECS:
        if len(payload) <= spec[2] - 2:
            chosen = spec
            break
    if chosen is None:
        raise ValueError(f"QR payload too long ({len(payload)} bytes; max 106)")
    version, size, data_cw, ec_cw, align = chosen

    # Bit stream: 0100 (byte mode) + 8-bit length + bytes + terminator + pad bytes
    bits: list[int] = [0, 1, 0, 0]
    for shift in range(7, -1, -1):
        bits.append((len(payload) >> shift) & 1)
    for byte in payload:
        for shift in range(7, -1, -1):
            bits.append((byte >> shift) & 1)
    cap_bits = data_cw * 8
    for _ in range(min(4, cap_bits - len(bits))):
        bits.append(0)
    while len(bits) % 8:
        bits.append(0)
    codewords = [
        int("".join(str(b) for b in bits[i : i + 8]), 2) for i in range(0, len(bits), 8)
    ]
    pad_toggle = (0xEC, 0x11)
    idx = 0
    while len(codewords) < data_cw:
        codewords.append(pad_toggle[idx % 2])
        idx += 1

    ec = _rs_remainder(codewords, ec_cw)
    all_cw = codewords + ec
    stream = [(cw >> shift) & 1 for cw in all_cw for shift in range(7, -1, -1)]

    grid: list[list[bool | None]] = [[None] * size for _ in range(size)]
    reserved: list[list[bool]] = [[False] * size for _ in range(size)]

    def set_mod(r: int, c: int, val: bool) -> None:
        if 0 <= r < size and 0 <= c < size:
            grid[r][c] = val
            reserved[r][c] = True

    def place_finder(top: int, left: int) -> None:
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = top + dr, left + dc
                if not (0 <= r < size and 0 <= c < size):
                    continue
                if dr in (-1, 7) or dc in (-1, 7):
                    set_mod(r, c, False)
                elif dr in (0, 6) or dc in (0, 6) or (2 <= dr <= 4 and 2 <= dc <= 4):
                    set_mod(r, c, True)
                else:
                    set_mod(r, c, False)

    place_finder(0, 0)
    place_finder(0, size - 7)
    place_finder(size - 7, 0)

    # Timing patterns
    for i in range(8, size - 8):
        val = (i % 2) == 0
        set_mod(6, i, val)
        set_mod(i, 6, val)

    # Alignment patterns (V2-V5)
    for ar in align:
        for ac in align:
            if reserved[ar][ac]:
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    val = max(abs(dr), abs(dc)) in (0, 2)
                    set_mod(ar + dr, ac + dc, val)

    # Reserve format info strips + dark module
    for i in range(9):
        if i != 6:
            reserved[8][i] = True
            reserved[i][8] = True
    for i in range(8):
        reserved[8][size - 1 - i] = True
        reserved[size - 1 - i][8] = True
    set_mod(4 * version + 9, 8, True)

    # Place data + EC bits in standard 2-column upward/downward zigzag, applying Mask 0 ((r+c)%2==0)
    bit_i = 0
    col = size - 1
    up = True
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if up else range(size)
        for r in rows:
            for dc in (0, -1):
                c = col + dc
                if reserved[r][c]:
                    continue
                raw_bit = stream[bit_i] if bit_i < len(stream) else 0
                bit_i += 1
                masked = raw_bit ^ (1 if (r + c) % 2 == 0 else 0)
                grid[r][c] = bool(masked)
        col -= 2
        up = not up

    # Write format information (MSB = bit 14 -> LSB = bit 0)
    fmt = qr_format_bits(ec_bits=0b01, mask=0)
    fmt_bits = [(fmt >> i) & 1 for i in range(14, -1, -1)]
    tl_coords = [
        (8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8),
        (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8),
    ]
    for (r, c), bit in zip(tl_coords, fmt_bits):
        grid[r][c] = bool(bit)
    for i in range(7):
        grid[size - 1 - i][8] = bool(fmt_bits[i])
    for i in range(8):
        grid[8][size - 8 + i] = bool(fmt_bits[7 + i])

    return [[bool(cell) for cell in row] for row in grid]


def qr_svg(text: str, *, pixel_size: int = 84) -> str:
    """Render a crisp inline SVG QR code with a 4-module quiet zone."""
    mat = qr_matrix(text)
    n = len(mat)
    quiet = 4
    total = n + quiet * 2
    rects = []
    for r, row in enumerate(mat):
        for c, dark in enumerate(row):
            if dark:
                rects.append(f'<rect x="{c + quiet}" y="{r + quiet}" width="1" height="1"/>')
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {total} {total}" '
        f'width="{pixel_size}" height="{pixel_size}" role="img" '
        f'aria-label="QR code linking to {html.escape(text, quote=True)}" shape-rendering="crispEdges">'
        f'<rect width="{total}" height="{total}" fill="#ffffff"/>'
        f'<g fill="#111111">{"".join(rects)}</g></svg>'
    )


# ---------------------------------------------------------------- Verbatim brief parser & print layout


def parse_brief(path: Path) -> tuple[dict[str, str], str]:
    raw = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", raw, re.DOTALL)
    if not m:
        return {}, raw
    meta: dict[str, str] = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    return meta, m.group(2).strip()


def _inline_md_print(text: str) -> str:
    """Render inline markdown faithfully for print (strips external URLs from link syntax while keeping label)."""
    escaped = html.escape(text)
    escaped = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"<u>\1</u>", escaped)
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", escaped)
    return escaped


def _body_to_print_html(body: str) -> tuple[str, str]:
    """Extract leading 'How to weigh in' box (if present) and convert remaining body verbatim to HTML."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
    weigh_in = ""
    rest: list[str] = []
    for i, para in enumerate(paragraphs):
        if i == 0 and para.startswith("**How to weigh in:**"):
            weigh_in = _inline_md_print(para)
        elif para.startswith("## Sources"):
            # Print edition points readers to the QR code for clickable City PDF links; keep compact source list
            rest.append(para)
        else:
            rest.append(para)

    blocks: list[str] = []
    for para in rest:
        if para.startswith("### "):
            blocks.append(f"<h3>{_inline_md_print(para[4:].strip())}</h3>")
        elif para.startswith("## "):
            blocks.append(f"<h2>{_inline_md_print(para[3:].strip())}</h2>")
        elif all(line.lstrip().startswith("- ") for line in para.splitlines()):
            items = "".join(
                f"<li>{_inline_md_print(line.lstrip()[2:].strip())}</li>"
                for line in para.splitlines()
            )
            blocks.append(f"<ul>{items}</ul>")
        elif para.startswith("Every figure links to a City record."):
            # Handled cleanly in the print footer alongside the QR code
            continue
        else:
            blocks.append(f"<p>{_inline_md_print(' '.join(para.splitlines()))}</p>")
    return weigh_in, "\n".join(blocks)


def render_print_html(repo: Path, brief_number: int) -> str:
    brief_path = repo / "content" / f"brief-{brief_number}.md"
    if not brief_path.is_file():
        raise FileNotFoundError(f"Brief not found: {brief_path}")
    meta, body = parse_brief(brief_path)
    url = f"{SITE}/brief/{brief_number}/"
    title = meta.get("title") or f"Brief #{brief_number}"
    eyebrow = meta.get("eyebrow") or f"Brief #{brief_number}"
    dek = meta.get("dek") or meta.get("description") or ""
    date_str = meta.get("date") or ""
    weigh_in_html, body_html = _body_to_print_html(body)
    qr = qr_svg(url, pixel_size=74)

    weigh_block = f'<div class="weigh-in">{weigh_in_html}</div>' if weigh_in_html else ""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Brief #{brief_number} — {html.escape(title)} | The San Jose Source (Print Edition)</title>
<style>
  @page {{ size: letter portrait; margin: 0.34in 0.42in 0.32in 0.42in; }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    font-family: -apple-system, BlinkMacSystemFont, "Helvetica Neue", Helvetica, Arial, sans-serif;
    font-size: 8.1pt; line-height: 1.3; color: #141414; background: #ffffff;
    -webkit-print-color-adjust: exact; print-color-adjust: exact;
  }}
  .page {{
    width: 100%; height: 10.30in;
    display: flex; flex-direction: column; justify-content: space-between;
  }}
  .masthead {{
    border-top: 2.4pt solid #141414; border-bottom: 1.2pt solid #141414;
    padding: 4pt 0; margin-bottom: 6pt;
    display: flex; justify-content: space-between; align-items: baseline;
  }}
  .brand {{ font-family: Georgia, "Times New Roman", serif; font-size: 13pt; font-weight: 700; letter-spacing: 0.02em; }}
  .meta-right {{ font-size: 7.4pt; color: #444444; text-align: right; }}
  .kicker {{ font-size: 7.4pt; font-weight: 700; text-transform: uppercase; letter-spacing: 0.07em; color: #8a5e00; margin-bottom: 2pt; }}
  h1 {{ font-family: Georgia, "Times New Roman", serif; font-size: 16pt; line-height: 1.12; margin-bottom: 4pt; color: #111111; }}
  .dek {{ font-size: 9pt; line-height: 1.3; color: #333333; margin-bottom: 6pt; }}
  .weigh-in {{
    background: #fcfaf4; border: 0.8pt solid #d4c49a; border-left: 2.5pt solid #b88100;
    padding: 5pt 7pt; margin-bottom: 7pt; font-size: 8pt; line-height: 1.3;
  }}
  .columns {{
    column-count: 2; column-gap: 16pt; column-rule: 0.5pt solid #dddddd;
    font-size: 7.9pt; line-height: 1.29;
  }}
  h2 {{
    font-family: Georgia, "Times New Roman", serif; font-size: 9.6pt; font-weight: 700;
    border-bottom: 0.7pt solid #cccccc; padding-bottom: 1.5pt;
    margin-top: 6pt; margin-bottom: 3pt; break-after: avoid;
  }}
  .columns > h2:first-child {{ margin-top: 0; }}
  h3 {{ font-size: 8.3pt; font-weight: 700; margin-top: 5pt; margin-bottom: 2pt; break-after: avoid; }}
  p {{ margin-bottom: 3.8pt; }}
  ul {{ padding-left: 11pt; margin-bottom: 4pt; }}
  li {{ margin-bottom: 2pt; }}
  u {{ text-decoration: none; font-weight: 600; }}
  .footer {{
    border-top: 1.4pt solid #141414; padding-top: 5pt; margin-top: 6pt;
    display: flex; justify-content: space-between; align-items: center; gap: 10pt;
  }}
  .footer-text {{ font-size: 7.4pt; line-height: 1.32; color: #333333; }}
  .footer-text strong {{ color: #111111; }}
  .qr-box {{ display: flex; align-items: center; gap: 7pt; flex-shrink: 0; }}
  .qr-caption {{ font-size: 7pt; line-height: 1.25; text-align: right; color: #333333; }}
</style>
</head>
<body>
<div class="page">
  <div>
    <div class="masthead">
      <div class="brand">THE SAN JOSE SOURCE</div>
      <div class="meta-right"><strong>Brief #{brief_number}</strong> &middot; Print Edition &middot; {html.escape(date_str)} &middot; By J Gonzales</div>
    </div>
    <div class="kicker">{html.escape(eyebrow)}</div>
    <h1>{html.escape(title)}</h1>
    <p class="dek">{html.escape(dek)}</p>
    {weigh_block}
    <div class="columns">
      {body_html}
    </div>
  </div>
  <div class="footer">
    <div class="footer-text">
      <strong>Every figure links to an official City of San José record.</strong><br>
      Independent San José publication &middot; Free, nonpartisan, record-linked &middot; By J Gonzales (&copy; 2026)<br>
      Read online &amp; click every City memo PDF: <strong>{html.escape(url)}</strong> &middot; Subscribe free: <strong>thesanjosesource.substack.com</strong>
    </div>
    <div class="qr-box">
      <div class="qr-caption"><strong>Scan for live<br>City PDF links</strong><br>brief/{brief_number}/</div>
      {qr}
    </div>
  </div>
</div>
</body>
</html>
"""


def find_chrome() -> str | None:
    candidates = [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        shutil.which("google-chrome") or "",
        shutil.which("chromium") or "",
    ]
    for cand in candidates:
        if cand and Path(cand).is_file():
            return cand
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--brief", type=int, required=True, help="Brief number N (reads content/brief-N.md).")
    parser.add_argument("--out", type=Path, default=None, help="Write print-ready HTML here.")
    parser.add_argument("--pdf", type=Path, default=None, help="Render 1-page US Letter PDF via headless Chrome.")
    args = parser.parse_args(argv)

    html_text = render_print_html(ROOT, args.brief)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write(html_text)
        print(f"Wrote print HTML: {args.out}")

    if args.pdf:
        chrome = find_chrome()
        if not chrome:
            raise SystemExit("Headless Chrome not found; pass --out <file.html> and print from a browser.")
        args.pdf.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as td:
            tmp_html = Path(td) / f"brief-{args.brief}.html"
            tmp_html.write_text(html_text, encoding="utf-8")
            subprocess.run(
                [
                    chrome,
                    "--headless=new",
                    "--disable-gpu",
                    "--no-pdf-header-footer",
                    f"--print-to-pdf={args.pdf.resolve()}",
                    tmp_html.resolve().as_uri(),
                ],
                check=True,
                capture_output=True,
            )
        print(f"Wrote 1-page print PDF: {args.pdf}")

    if not args.out and not args.pdf:
        print(f"Rendered print edition for Brief #{args.brief} ({len(html_text)} bytes). Pass --out or --pdf.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
