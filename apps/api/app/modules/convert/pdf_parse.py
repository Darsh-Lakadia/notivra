"""PDFs to page content, as well as it goes: the text, in paragraphs.

PDFs keep where letters are, not what they mean, so headings, lists and tables come over as
paragraphs.
"""

import re

import pypdfium2

from app.modules.convert.model import ImportedDocument
from app.modules.convert.nodes import Node

MAX_PAGES = 500
_PARAGRAPH_BREAK = re.compile(r"\n\s*\n")
_SPACE = re.compile(r"[ \t\r\f\v]+")
# A line that ends a sentence, or is short, ends its paragraph.
_ENDS_PARAGRAPH = re.compile(r"[.!?:;]\s*$")
_SHORT_LINE = 60


def _paragraphs(text: str) -> list[str]:
    paragraphs: list[str] = []
    for block in _PARAGRAPH_BREAK.split(text.replace("\r\n", "\n")):
        current: list[str] = []
        for raw in block.split("\n"):
            line = _SPACE.sub(" ", raw).strip()
            if not line:
                continue
            # Words split at the end of a line.
            if current and current[-1].endswith("-") and line[:1].islower():
                current[-1] = current[-1][:-1] + line
            else:
                current.append(line)
            if _ENDS_PARAGRAPH.search(line) and len(line) < _SHORT_LINE:
                paragraphs.append(" ".join(current))
                current = []
        if current:
            paragraphs.append(" ".join(current))
    return paragraphs


def parse_pdf(data: bytes, *, fallback_title: str) -> ImportedDocument:
    document = pypdfium2.PdfDocument(data)
    try:
        warnings = ["PDFs are brought over as text: headings, lists, tables and pictures are not."]
        if len(document) > MAX_PAGES:
            warnings.append(f"Only the first {MAX_PAGES} pages were brought over.")
        content: list[Node] = []
        for index in range(min(len(document), MAX_PAGES)):
            page = document[index]
            text = page.get_textpage().get_text_range()
            content.extend(
                {"type": "paragraph", "content": [{"type": "text", "text": paragraph}]}
                for paragraph in _paragraphs(text)
            )
        title = str(document.get_metadata_dict().get("Title") or "").strip()
    finally:
        document.close()
    return ImportedDocument(
        title=title or fallback_title,
        content={"type": "doc", "content": content or [{"type": "paragraph"}]},
        warnings=warnings,
    )
