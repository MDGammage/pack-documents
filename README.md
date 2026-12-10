# pack-documents

A jig pack (framework, packs and products design D1, D5 and D6). It turns a project's Markdown into a printable PDF or a Word document, and checks that an Office file opens. It comes with the skill that says how to use them and the tests that hold them.

- `python/documents_pack/`:
  - `markdown_pdf`: Markdown to HTML (`to_html`, `to_html_body`, `inline`, `demoji`) and to PDF through LibreOffice (`render`, `convert`);
  - `markdown_docx`: Markdown to `.docx` with python-docx (`render`), read back once saved;
  - `office_integrity`: `check_office_zip`, `scan_office_files` and `is_office_zip`, which read every entry of an Office zip.
- `bin/doc-tools`: the same from a shell (`pdf`, `docx`, `check`).
- `skills/documents/SKILL.md`: the rules, for the seats.
- `tests/`: run with `python3 -m unittest discover -s tests -t .`. They need python-docx, and LibreOffice with DejaVu fonts for the PDF test (it skips without `soffice`).
  - `tests/reference/` holds verbatim code of the PMA modules the pack came from (the commit is in `SOURCE_COMMIT`). The pack's output is held equal to theirs on made-up documents.

Where it came from: PMA's `scripts/md_pdf.py`, `scripts/md_to_docx.py` and `utils/office_integrity.py`. Every document in the tests is made up.

A product pins it in `.jig/config.toml`:

```toml
[packs]
documents = "v0.1.0"
```

Versions are tags `vX.Y.Z`. A tag is never moved.
