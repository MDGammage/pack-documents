"""Markdown to a printable PDF, through LibreOffice.

Most hosts that print have LibreOffice and nothing else that renders (no
pandoc, no weasyprint, no headless browser, no LaTeX). So this is a small
Markdown front-end onto that converter. Three choices were learned by looking
at printed pages, and each is held by a test:

1. Emoji status glyphs print as empty boxes where no emoji font is installed.
   They are mapped to characters DejaVu Sans carries (``GLYPHS``), which also
   read better in black and white.
2. LibreOffice's HTML filter redraws a bordered ``<div>``'s border around every
   ``<li>`` inside it. A quote is a ``<blockquote>``. Do not "simplify" that back.
3. The leading and paragraph margins are tight on purpose: a single orphan line
   on a last page is waste on paper. Changing them re-paginates every document.

It is a print path. It writes one PDF, or with ``html_only`` the HTML, to the
folder it is given, and nothing else.
"""
from __future__ import annotations

import argparse
import html as html_mod
import logging
import re
import subprocess
import sys
import tempfile
from pathlib import Path


log = logging.getLogger("documents_pack.markdown_pdf")

SOFFICE_TIMEOUT = 600

# A print host often carries no emoji font, so these render as tofu. The replacements are all
# in DejaVu Sans and survive a black-and-white print, which the emoji would not
# have done legibly even if the glyphs existed.
GLYPHS = {
    "\U0001F534": "●",   # red circle    -> BLACK CIRCLE
    "⚠️": "▲",  # warning sign  -> BLACK UP-POINTING TRIANGLE
    "⚠": "▲",
    "✅": "✓",       # check button  -> CHECK MARK
    "⚖️": "◆",  # balance scale -> BLACK DIAMOND
    "⚖": "◆",
    "️": "",             # any stray variation selector
}

CSS = """
@page { margin: 1.5cm; }
body { font-family: "DejaVu Sans"; font-size: 9.5pt; line-height: 1.18; }
h1 { font-size: 17pt; margin: 0 0 2mm 0; }
h2 { font-size: 12.5pt; margin: 3mm 0 1mm 0; }
h3 { font-size: 10.5pt; margin: 2.5mm 0 1mm 0; }
h4, h5, h6 { font-size: 10pt; margin: 2mm 0 1mm 0; }
p  { margin: 0 0 1.6mm 0; }
ul, ol { margin: 0 0 2mm 0; padding-left: 6mm; }
li { margin: 0 0 0.6mm 0; }
blockquote { margin: 0 0 2.5mm 5mm; }
table { border-collapse: collapse; width: 100%; margin: 2mm 0 3mm 0; font-size: 9pt; }
th { background: #e8e8e8; text-align: left; }
th, td { border: 1px solid #808080; padding: 1.5mm; vertical-align: top; }
code { font-family: "DejaVu Sans Mono"; font-size: 8.5pt; }
hr { border: 0; border-top: 1px solid #b0b0b0; margin: 2.5mm 0; }
"""

_BLOCK_START = re.compile(r"^\s*(#{1,6}\s|[-*+]\s|\d+\.\s|>|\|)")
_RULE = re.compile(r"^(---+|\*\*\*+|___+)$")


def demoji(text: str) -> str:
    """Replace glyphs a print host has no font for. Order matters: the variation-selector
    forms must be tried before their bare code points."""
    for bad, good in GLYPHS.items():
        text = text.replace(bad, good)
    return text


def inline(text: str) -> str:
    """Inline Markdown -> HTML, escaping first so document text cannot inject."""
    out = html_mod.escape(text)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    # Print has no hyperlinks: keep the label, drop the URL chrome.
    out = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1", out)
    out = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", out)
    out = re.sub(r"(?<![*\w])\*([^*\n]+)\*(?!\*)", r"<i>\1</i>", out)
    out = re.sub(r"~~([^~]+)~~", r"<s>\1</s>", out)
    return out


def _is_table_rule(line: str) -> bool:
    return bool(re.match(r"^\s*\|?[\s:|-]+\|[\s:|-]*$", line)) and "-" in line


def _cells(row: str) -> list[str]:
    return [c.strip() for c in row.strip().strip("|").split("|")]


def to_html_body(md: str) -> str:
    """Markdown -> an HTML fragment. Scoped to what plain project documents use."""
    md = demoji(md)
    lines = md.split("\n")
    out: list[str] = []
    i = 0
    while i < len(lines):
        stripped = lines[i].strip()

        if not stripped:
            i += 1
            continue

        if _RULE.match(stripped):
            out.append("<hr/>")
            i += 1
            continue

        heading = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if heading:
            level = len(heading.group(1))
            out.append(f"<h{level}>{inline(heading.group(2))}</h{level}>")
            i += 1
            continue

        if stripped.startswith("|") and i + 1 < len(lines) and _is_table_rule(lines[i + 1]):
            header = _cells(stripped)
            i += 2
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(_cells(lines[i].strip()))
                i += 1
            parts = ['<table border="1" cellspacing="0" cellpadding="5">', "<tr>"]
            parts += [f"<th>{inline(c)}</th>" for c in header]
            parts.append("</tr>")
            for row in rows:
                parts.append("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in row) + "</tr>")
            parts.append("</table>")
            out.append("".join(parts))
            continue

        if stripped.startswith(">"):
            quoted = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                quoted.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            # <blockquote>, never a bordered <div>: LibreOffice's HTML filter
            # redraws a div's border around every <li> the div contains.
            out.append("<blockquote>" + to_html_body("\n".join(quoted)) + "</blockquote>")
            continue

        bullet = re.match(r"^([-*+]|\d+\.)\s+(.*)$", stripped)
        if bullet:
            ordered = bool(re.match(r"^\d+\.$", bullet.group(1)))
            items: list[str] = []
            while i < len(lines):
                line = lines[i]
                match = re.match(r"^\s*([-*+]|\d+\.)\s+(.*)$", line)
                if match:
                    items.append(match.group(2))
                    i += 1
                elif line.strip() and line[:1].isspace() and items:
                    items[-1] += " " + line.strip()   # wrapped continuation line
                    i += 1
                else:
                    break
            tag = "ol" if ordered else "ul"
            out.append(f"<{tag}>" + "".join(f"<li>{inline(x)}</li>" for x in items) + f"</{tag}>")
            continue

        para: list[str] = []
        while (i < len(lines) and lines[i].strip()
               and not _BLOCK_START.match(lines[i])
               and not _RULE.match(lines[i].strip())):
            para.append(lines[i].strip())
            i += 1
        if para:
            out.append(f"<p>{inline(' '.join(para))}</p>")
        else:
            i += 1                                    # guard: never spin
    return "\n".join(out)


def to_html(md: str, title: str) -> str:
    return (
        "<html><head><meta charset='utf-8'>"
        f"<title>{html_mod.escape(title)}</title>"
        f"<style>{CSS}</style></head><body>{to_html_body(md)}</body></html>"
    )


def convert(html: str, stem: str, outdir: Path, soffice: str = "soffice") -> Path:
    """HTML -> PDF through LibreOffice. A private profile so concurrent runs
    cannot collide."""
    outdir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="md_pdf_") as tmp:
        source = Path(tmp) / f"{stem}.html"
        source.write_text(html, encoding="utf-8")
        subprocess.run(
            [soffice, f"-env:UserInstallation=file://{tmp}/profile", "--headless",
             "--convert-to", "pdf", "--outdir", str(outdir), str(source)],
            capture_output=True, text=True, timeout=SOFFICE_TIMEOUT, check=True,
        )
    produced = outdir / f"{stem}.pdf"
    if not produced.exists():
        raise RuntimeError(f"soffice produced no PDF for {stem}")
    return produced


def render(src: Path, outdir: Path, html_only: bool = False, soffice: str = "soffice") -> Path:
    html = to_html(src.read_text(encoding="utf-8"), src.stem)
    if html_only:
        outdir.mkdir(parents=True, exist_ok=True)
        target = outdir / f"{src.stem}.html"
        target.write_text(html, encoding="utf-8")
        return target
    return convert(html, src.stem, outdir, soffice)
