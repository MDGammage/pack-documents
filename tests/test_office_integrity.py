"""office_integrity: a file that landed is not a file that opens. Made-up containers, each damaged one way."""
import shutil
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path

from tests import _paths  # noqa: F401
from documents_pack import office_integrity as oi
import pma_office_integrity as ref


def corrupt(path, suffix=".xml"):
    """Flip a byte inside one entry's data so its CRC fails. Returns the entry's name."""
    data = bytearray(path.read_bytes())
    with zipfile.ZipFile(path) as z:
        info = next(i for i in z.infolist() if i.filename.endswith(suffix) and i.file_size > 50)
    off = info.header_offset
    name_len, extra_len = struct.unpack("<HH", data[off + 26:off + 30])
    data[off + 30 + name_len + extra_len + 10] ^= 0xFF
    path.write_bytes(bytes(data))
    return info.filename


def container(path, stored=False):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", "<w:document>" + "x" * 5000 + "</w:document>")
        if stored:
            z.writestr("word/fonts/font1.fntdata", b"F" * 4096, compress_type=zipfile.ZIP_STORED)
    return path


class Integrity(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def both(self, path):
        got = oi.check_office_zip(path)
        self.assertEqual(got, ref.check_office_zip(path))
        return got

    def test_a_clean_file_passes(self):
        self.assertIsNone(self.both(container(self.tmp / "ok.docx")))

    def test_a_stored_entry_with_a_bad_crc_is_named(self):
        p = container(self.tmp / "s.docx", stored=True)
        corrupt(p, ".fntdata")
        self.assertEqual(self.both(p), "bad CRC: word/fonts/font1.fntdata")

    def test_a_damaged_deflated_entry_is_named(self):
        p = container(self.tmp / "d.docx")
        entry = corrupt(p)
        problem = self.both(p)
        self.assertIn(entry, problem)
        self.assertTrue(problem.startswith(("bad CRC", "corrupt entry")))

    def test_not_a_zip_and_missing_are_reported_not_raised(self):
        p = self.tmp / "ole2.docx"
        p.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64)
        self.assertTrue(self.both(p).startswith("not a zip"))
        self.assertTrue(self.both(self.tmp / "nope.pptx").startswith("unreadable"))

    def test_scan_walks_office_files_only_and_skips_lock_files(self):
        (self.tmp / "a" / "b").mkdir(parents=True)
        container(self.tmp / "a" / "good.pptx")
        corrupt(container(self.tmp / "a" / "b" / "bad.xlsx"))
        (self.tmp / "a" / "~$bad.docx").write_bytes(b"garbage")
        (self.tmp / "a" / "notes.txt").write_bytes(b"garbage")
        got = oi.scan_office_files(self.tmp)
        self.assertEqual([p.name for p, _ in got], ["bad.xlsx"])
        self.assertEqual(got, ref.scan_office_files(self.tmp))
        self.assertEqual(oi.scan_office_files(self.tmp / "a" / "good.pptx"), [])

    def test_the_suffix_gate(self):
        for name, want in (("x.pptx", True), ("x.PPTX", True), ("x.docx", True), ("x.xlsm", True),
                           ("x.pdf", False), ("x.ppt", False), ("x.txt", False)):
            self.assertIs(oi.is_office_zip(name), want, name)
        self.assertEqual(oi.OFFICE_ZIP_SUFFIXES, ref.OFFICE_ZIP_SUFFIXES)


if __name__ == "__main__":
    unittest.main()
