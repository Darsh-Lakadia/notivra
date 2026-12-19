# ADR-0012: Export and import pipelines

- **Status:** Accepted
- **Date:** 2026-12-16

## Decision
- **Exports** run as background jobs. The Yjs state becomes ProseMirror JSON (generic conversion), then:
  - HTML, Markdown and JSON through our own renderers;
  - **PDF with WeasyPrint**, from HTML with a print stylesheet;
  - **DOCX with python-docx**.
- **Imports:**
  - Markdown with markdown-it-py;
  - HTML sanitized with nh3, then parsed;
  - DOCX with mammoth, then the HTML pipeline;
  - PDF with pdfplumber (best effort);
  - all producing a new Y.Doc.
- A **contract test** requires every editor node and mark type to have an exporter.
- A fixture corpus tests round-trip fidelity.

## Alternatives considered
- **Headless Chromium for PDF.** Best fidelity, but a heavy image (hundreds of MB) and high memory use. A possible later option behind the same interface.
- **Pandoc.** Broad format coverage, but an external GPL binary and less control over styling.
- **PyMuPDF.** Rejected because it is AGPL ([ADR-0014](0014-license-driven-dependency-choices.md)).

## Consequences
The rendering stack is pure Python and runs on the worker image. WeasyPrint needs Pango in the image, which is handled in the Dockerfile.
