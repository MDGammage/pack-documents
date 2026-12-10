"""bin/doc-tools from a shell."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from tests import _paths

TOOL = os.path.join(_paths.ROOT, "bin", "doc-tools")


def run(*args):
    return subprocess.run([sys.executable, TOOL, *args], capture_output=True, text=True, timeout=120)


class Cli(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def test_help(self):
        r = run("--help")
        self.assertEqual(r.returncode, 0)
        self.assertIn("pdf", r.stdout)

    def test_pdf_html_only_and_a_missing_source(self):
        src = self.tmp / "b.md"
        src.write_text("# Hi", encoding="utf-8")
        r = run("pdf", str(src), str(self.tmp / "nope.md"), "--outdir", str(self.tmp / "o"), "--html-only")
        self.assertEqual(r.returncode, 1)
        self.assertIn("not a file", r.stderr)
        self.assertIn("<h1>Hi</h1>", (self.tmp / "o" / "b.html").read_text())

    def test_check(self):
        with zipfile.ZipFile(self.tmp / "ok.docx", "w") as z:
            z.writestr("word/document.xml", "<x/>")
        self.assertEqual(run("check", str(self.tmp)).returncode, 0)
        (self.tmp / "bad.pptx").write_bytes(b"not a zip")
        r = run("check", str(self.tmp))
        self.assertEqual(r.returncode, 1)
        self.assertIn("bad.pptx: not a zip", r.stdout)

    def test_docx(self):
        try:
            import docx  # noqa: F401
        except ImportError:
            self.skipTest("python-docx is not installed")
        src = self.tmp / "p.md"
        src.write_text("# T\n\n| A |\n|---|\n| 1 |\n", encoding="utf-8")
        r = run("docx", str(src), str(self.tmp / "p.docx"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("1 tables; testzip ok", r.stdout)


if __name__ == "__main__":
    unittest.main()
