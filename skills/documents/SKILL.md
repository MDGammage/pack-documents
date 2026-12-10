---
name: documents
description: How to turn a project's Markdown into a printable PDF or a Word document, and how to check that an Office file opens, with pack-documents. Use when a product that pins pack-documents prints a brief, publishes a document as .docx, or receives .docx/.pptx/.xlsx files from a sync.
---

# Documents, with pack-documents

The pack renders and checks. The product decides what to render, where the output goes, and who sees it.

## Rules

- **Markdown is the source.** Edit the `.md`, then render again. Never edit a rendered PDF or `.docx` by hand.
- **Print through `markdown_pdf`.** It needs LibreOffice (`soffice`) and DejaVu fonts. Look at the first printed
  page of a new kind of document: the tests hold the known traps, not every layout.
- **Keep to the Markdown it knows.** Headings, paragraphs, one level of list, pipe tables, quotes, `code`, **bold**,
  *italic*, ~~strike~~. Anything else comes out as plain text. Links keep their label and lose the URL on paper.
- **Check every Office file a sync brings in.** `office_integrity.check_office_zip(path)` reads every entry. A file
  that exists is not a file that opens. It reports and never repairs: fetch the file again.
- **Nothing private goes in this repository.** It is public. Test documents are made up.

## Tools

- `bin/doc-tools pdf SOURCE.md --outdir DIR [--html-only]`
- `bin/doc-tools docx SOURCE.md OUT.docx`
- `bin/doc-tools check PATH...`
- From Python: `documents_pack.markdown_pdf` (`to_html`, `render`), `documents_pack.markdown_docx` (`render`),
  `documents_pack.office_integrity` (`check_office_zip`, `scan_office_files`, `is_office_zip`).
