"""markdown_pdf: Markdown to HTML to PDF. Each choice learned from a printed page has a test that fails if it is
reverted; the HTML is held equal to PMA's md_pdf on made-up documents."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests import _paths  # noqa: F401
from documents_pack import markdown_pdf as mp
import pma_md_pdf as ref

DOCS = [
    "# Title\n\nA paragraph\nwrapped on two lines.\n\n## Part\n\n- one\n- two\n  continued\n\n1. first\n2. second\n",
    "> lead in\n>\n> - a\n> - b\n\n| A | B |\n|:--|--:|\n| **1** | `2` |\n| ~~x~~ | *y* |\n\n---\n\nend",
    "⚠️ caution \U0001F534 critical ✅ done ⚖️ ruling <b>raw</b> & [label](https://example.com/x)",
    "| not | a table |\n| still not one |\n\n#### Four\n\n***\n\n___\n\nSETTING_NAME_WITH_UNDERSCORES",
    "", "\n\n\n", "- only\n- a list", "plain",
]


class SameAsSource(unittest.TestCase):
    def test_the_html_is_the_source_modules(self):
        for md in DOCS:
            with self.subTest(md=md[:20]):
                self.assertEqual(mp.to_html(md, "t"), ref.to_html(md, "t"))

    def test_the_tables_are_the_source_modules(self):
        self.assertEqual(mp.CSS, ref.CSS)
        self.assertEqual(mp.GLYPHS, ref.GLYPHS)
        self.assertEqual(mp.SOFFICE_TIMEOUT, ref.SOFFICE_TIMEOUT)


class Glyphs(unittest.TestCase):
    def test_each_unprintable_glyph_is_replaced(self):
        for emoji, good in (("\U0001F534", "●"), ("⚠️", "▲"), ("✅", "✓"),
                            ("⚖️", "◆")):
            self.assertEqual(mp.demoji("x %s y" % emoji), "x %s y" % good)

    def test_ordinary_text_is_left_alone(self):
        text = "Sizing: 4 vCPU - 16 GB - no GPU (see the plan, section 2)."
        self.assertEqual(mp.demoji(text), text)


class Inline(unittest.TestCase):
    def test_marks(self):
        self.assertEqual(mp.inline("**a** and *b*"), "<b>a</b> and <i>b</i>")
        self.assertNotIn("<i>", mp.inline("**bold**"))
        self.assertEqual(mp.inline("run `soffice` now"), "run <code>soffice</code> now")
        self.assertEqual(mp.inline("~~gone~~"), "<s>gone</s>")

    def test_a_link_keeps_its_label_and_drops_the_url(self):
        out = mp.inline("see [the wiki](https://example.com/x)")
        self.assertIn("the wiki", out)
        self.assertNotIn("example.com", out)

    def test_markup_is_escaped_and_underscores_survive(self):
        out = mp.inline("<script>alert(1)</script> & co")
        self.assertNotIn("<script>", out)
        self.assertIn("&lt;script&gt;", out)
        self.assertEqual(mp.inline("A_B_C"), "A_B_C")


class Blocks(unittest.TestCase):
    def test_headings_rules_and_paragraphs(self):
        for level in (1, 2, 3, 4):
            self.assertIn("<h%d>Title</h%d>" % (level, level), mp.to_html_body("#" * level + " Title"))
        for rule in ("---", "***", "___"):
            self.assertIn("<hr/>", mp.to_html_body(rule))
        self.assertIn("<p>one two</p>", mp.to_html_body("one\ntwo"))

    def test_lists(self):
        self.assertEqual(mp.to_html_body("- a\n- b").count("<li>"), 2)
        self.assertIn("<ol>", mp.to_html_body("1. a\n2. b"))
        self.assertIn("<li>first part continued here</li>", mp.to_html_body("- first part\n  continued here\n- second"))

    def test_a_quote_is_a_blockquote_and_never_a_bordered_div(self):
        body = mp.to_html_body("> - a\n> - b")
        self.assertNotIn("<div", body)
        self.assertEqual((body.count("<blockquote>"), body.count("<li>")), (1, 2))
        self.assertNotIn("border-left", mp.CSS)

    def test_tables(self):
        body = mp.to_html_body("| A | B |\n|:--|--:|\n| **1** | 2 |")
        self.assertIn("<th>A</th>", body)
        self.assertIn("<td><b>1</b></td>", body)
        self.assertNotIn("<table", mp.to_html_body("| not | a table |\n| still not one |"))

    def test_the_document(self):
        doc = mp.to_html("# x", "My Brief")
        self.assertIn("charset='utf-8'", doc)
        self.assertIn("<title>My Brief</title>", doc)
        self.assertIn("DejaVu Sans", doc)


class Soffice(unittest.TestCase):
    """The seam to LibreOffice, with a stand-in that writes the PDF it would have written."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.calls = []

        def run(cmd, **kw):
            self.calls.append((cmd, kw))
            out = Path(cmd[cmd.index("--outdir") + 1])
            (out / (Path(cmd[-1]).stem + ".pdf")).write_bytes(b"%PDF-1.4 stub")
            return subprocess.CompletedProcess(cmd, 0, "", "")
        patch = mock.patch.object(mp.subprocess, "run", run)
        patch.start()
        self.addCleanup(patch.stop)

    def test_a_private_profile_a_bound_and_a_check(self):
        out = mp.convert("<html></html>", "brief", self.tmp / "a" / "b", soffice="/opt/lo/soffice")
        self.assertEqual(out, self.tmp / "a" / "b" / "brief.pdf")
        cmd, kw = self.calls[0]
        self.assertEqual(cmd[0], "/opt/lo/soffice")
        self.assertTrue(any(a.startswith("-env:UserInstallation=file://") for a in cmd))
        self.assertIn("--headless", cmd)
        self.assertEqual((kw["timeout"], kw["check"]), (mp.SOFFICE_TIMEOUT, True))

    def test_no_pdf_is_an_error(self):
        with mock.patch.object(mp.subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, "", "")):
            with self.assertRaisesRegex(RuntimeError, "no PDF"):
                mp.convert("<html></html>", "brief", self.tmp)

    def test_html_only_never_calls_soffice(self):
        src = self.tmp / "brief.md"
        src.write_text("# Hello", encoding="utf-8")
        out = mp.render(src, self.tmp / "out", html_only=True)
        self.assertEqual(out.suffix, ".html")
        self.assertIn("<h1>Hello</h1>", out.read_text())
        self.assertEqual(self.calls, [])
        self.assertEqual(mp.render(src, self.tmp / "out").name, "brief.pdf")


@unittest.skipUnless(shutil.which("soffice"), "LibreOffice is not installed")
class RealPdf(unittest.TestCase):
    def test_a_made_up_document_prints(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        src = tmp / "brief.md"
        src.write_text(DOCS[0] + DOCS[1], encoding="utf-8")
        out = mp.render(src, tmp / "out")
        self.assertTrue(out.read_bytes().startswith(b"%PDF"))


if __name__ == "__main__":
    unittest.main()
