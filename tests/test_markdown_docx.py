"""markdown_docx: Markdown to Word. The document body is held equal to PMA's md_to_docx on made-up documents."""
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path

from tests import _paths  # noqa: F401

try:
    import docx  # noqa: F401
except ImportError:                     # the check installs it; a bare machine skips
    docx = None

DOC = """# Plan

A paragraph with **bold**, `code`, ~~strike~~ and *italic*,
wrapped onto a second line.

## Steps

- one
- two
  continued
  - nested
1. first
2. second

| Item | Count |
|------|------:|
| bolts | **4** |
| nuts | 4 |

### Notes

- a list item with a table under it
  | A | B |
  |---|---|
  | 1 | 2 |

Last line \\*not italic\\*.
"""


@unittest.skipIf(docx is None, "python-docx is not installed")
class Docx(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.src = self.tmp / "plan.md"
        self.src.write_text(DOC, encoding="utf-8")

    @staticmethod
    def body(path):
        with zipfile.ZipFile(path) as z:
            return z.read("word/document.xml"), z.read("word/styles.xml")

    def test_the_body_is_the_source_modules(self):
        from documents_pack import markdown_docx
        import pma_md_to_docx as ref
        got = markdown_docx.render(self.src, self.tmp / "a" / "pack.docx")
        want = ref.render(self.src, self.tmp / "b" / "pma.docx")
        self.assertEqual(got, want)
        self.assertEqual(self.body(self.tmp / "a" / "pack.docx"), self.body(self.tmp / "b" / "pma.docx"))

    def test_what_it_renders(self):
        from documents_pack import markdown_docx
        out = self.tmp / "plan.docx"
        paragraphs, tables = markdown_docx.render(self.src, out)
        self.assertEqual(tables, 2)
        d = docx.Document(out)
        styles = [p.style.name for p in d.paragraphs]
        self.assertIn("Heading 1", styles)
        self.assertIn("List Bullet 2", styles)
        self.assertIn("List Number", styles)
        first = next(p for p in d.paragraphs if p.text.startswith("A paragraph"))
        self.assertTrue(any(r.bold and r.text == "bold" for r in first.runs))
        self.assertTrue(any(r.font.strike and r.text == "strike" for r in first.runs))
        self.assertEqual(d.tables[0].cell(0, 0).text, "Item")
        self.assertTrue(d.tables[0].cell(0, 0).paragraphs[0].runs[0].bold)


if __name__ == "__main__":
    unittest.main()
