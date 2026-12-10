"""Office-container integrity: a file that landed on disk is not a file that
opens.

Every modern Office document (.pptx/.docx/.xlsx and their macro and template
siblings) is a zip archive, with a CRC-32 for every entry. A sync or a pull can
leave one on disk with a bad entry, and nothing that only checks the file
exists will notice. Office will refuse to open it. This module reads every
entry and says which one is bad. It reports; it never repairs.
"""
from __future__ import annotations

import zipfile
import zlib
from pathlib import Path

# Office Open XML containers. Legacy .doc/.ppt/.xls are OLE2, not zip, and a
# .docx that is secretly OLE2 is reported
# here as "not a zip" — which is also true, and also worth knowing.
OFFICE_ZIP_SUFFIXES = frozenset({
    ".pptx", ".pptm", ".potx",
    ".docx", ".docm", ".dotx",
    ".xlsx", ".xlsm", ".xltx",
})


def is_office_zip(path: Path | str) -> bool:
    return Path(path).suffix.lower() in OFFICE_ZIP_SUFFIXES


def check_office_zip(path: Path | str) -> str | None:
    """None when every entry's CRC checks out; otherwise one line saying what
    is wrong — the first bad entry's name, or why the file is not a zip.

    Reads the whole archive (testzip decompresses every entry), so on a
    700 MB deck this takes seconds, not milliseconds. That is the point.
    """
    path = Path(path)
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile as e:
        return f"not a zip: {e}"
    except OSError as e:
        return f"unreadable: {e.strerror or e}"
    # Entry by entry rather than testzip(): testzip only catches the CRC
    # mismatch of a STORED entry. A damaged DEFLATED
    # entry raises zlib.error out of testzip instead, and that is just as
    # much a deck PowerPoint will refuse.
    with z:
        for info in z.infolist():
            try:
                with z.open(info) as fh:
                    while fh.read(1 << 20):
                        pass
            except zipfile.BadZipFile:
                return f"bad CRC: {info.filename}"
            except (zlib.error, EOFError, OSError, RuntimeError, ValueError) as e:
                return f"corrupt entry: {info.filename} ({e})"
    return None


def scan_office_files(root: Path | str) -> list[tuple[Path, str]]:
    """Every Office container under `root` (any depth) that fails the check,
    as (path, problem). An empty list means the tree is clean; it does not
    mean the tree has any Office files in it — count them yourself."""
    root = Path(root)
    problems: list[tuple[Path, str]] = []
    paths = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
    for p in paths:
        if not is_office_zip(p) or p.name.startswith("~$"):
            continue  # an Office lock file is not a document
        problem = check_office_zip(p)
        if problem:
            problems.append((p, problem))
    return problems
