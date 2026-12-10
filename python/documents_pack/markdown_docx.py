"""Markdown to a Word document, with python-docx.

For a team that reads Word on SharePoint rather than Markdown in a repository,
where pandoc is not installed. It renders headings (three levels), paragraphs,
bullet and numbered lists (one level of nesting), pipe tables (also indented
inside a list item), and inline **bold**, `code`, ~~strike~~ and *italic*.
Anything fancier is left as text. After saving, it reads the file back: a file
that landed is not a file that opens.
"""
from __future__ import annotations

import argparse
import re
import zipfile
from pathlib import Path

from docx import Document
from docx.shared import Pt

INLINE = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`|~~[^~]+~~|\*[^*]+\*)")
RULE = re.compile(r":?-{2,}:?")
ITEM = re.compile(r"^(\s*)([-*]|\d+\.)\s+(.*)")


def _runs(par, text: str) -> None:
    for tok in INLINE.split(text):
        if not tok:
            continue
        if tok.startswith("**"):
            par.add_run(tok[2:-2]).bold = True
        elif tok.startswith("`"):
            par.add_run(tok[1:-1]).font.name = "Consolas"
        elif tok.startswith("~~"):
            par.add_run(tok[2:-2]).font.strike = True
        elif tok.startswith("*") and tok.endswith("*") and len(tok) > 2:
            par.add_run(tok[1:-1]).italic = True
        else:
            par.add_run(tok.replace("\\*", "*"))


def render(src: Path, out: Path) -> tuple[int, int]:
    lines = src.read_text(encoding="utf-8").splitlines()
    doc = Document()
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = "Aptos", Pt(11)
    is_table = lambda l: l.lstrip().startswith("|")  # noqa: E731
    buf: list[str] = []

    def flush() -> None:
        if buf:
            _runs(doc.add_paragraph(), " ".join(x.strip() for x in buf))
            buf.clear()

    i = 0
    while i < len(lines):
        line = lines[i]
        for level, prefix in ((0, "# "), (1, "## "), (2, "### ")):
            if line.startswith(prefix):
                flush()
                doc.add_heading(line[len(prefix):].strip(), level)
                break
        else:
            if is_table(line):
                flush()
                rows = []
                while i < len(lines) and is_table(lines[i]):
                    cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                    if not all(RULE.fullmatch(c) for c in cells):
                        rows.append(cells)
                    i += 1
                ncol = max(len(r) for r in rows)
                table = doc.add_table(rows=len(rows), cols=ncol)
                table.style = "Table Grid"
                for ri, r in enumerate(rows):
                    for ci in range(ncol):
                        cell = table.cell(ri, ci)
                        cell.text = ""
                        _runs(cell.paragraphs[0], r[ci] if ci < len(r) else "")
                        if ri == 0:
                            for run in cell.paragraphs[0].runs:
                                run.bold = True
                doc.add_paragraph()
                continue
            m = ITEM.match(line)
            if m:
                flush()
                indent, marker, text = m.groups()
                j = i + 1
                while (j < len(lines) and lines[j].startswith("  ")
                       and not ITEM.match(lines[j]) and not is_table(lines[j])):
                    text += " " + lines[j].strip()
                    j += 1
                style = ("List Number" if marker[0].isdigit()
                         else "List Bullet 2" if indent else "List Bullet")
                _runs(doc.add_paragraph(style=style), text)
                i = j
                continue
            if not line.strip():
                flush()
            else:
                buf.append(line)
        i += 1
    flush()
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out)
    zipfile.ZipFile(out).testzip()  # a file that landed is not a file that opens
    check = Document(out)
    return len(check.paragraphs), len(check.tables)
