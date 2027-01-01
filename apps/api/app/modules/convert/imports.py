"""Reading an imported file, by its format."""

import zipfile

from pypdfium2 import PdfiumError

from app.modules.convert.docx_parse import parse_docx
from app.modules.convert.html_parse import parse_html
from app.modules.convert.markdown_parse import parse_markdown
from app.modules.convert.model import ImportedDocument
from app.modules.convert.pdf_parse import parse_pdf


def _text(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("The file is not text in UTF-8.") from exc


def parse_import(data: bytes, import_format: str, fallback_title: str) -> ImportedDocument:
    """Raises ValueError, with a message for the user, when the file cannot be read."""
    match import_format:
        case "markdown":
            return parse_markdown(_text(data), fallback_title=fallback_title)
        case "html":
            return parse_html(_text(data), fallback_title=fallback_title)
        case "docx":
            try:
                return parse_docx(data, fallback_title=fallback_title)
            except (zipfile.BadZipFile, KeyError) as exc:
                raise ValueError("The file is not a Word document.") from exc
        case "pdf":
            try:
                return parse_pdf(data, fallback_title=fallback_title)
            except PdfiumError as exc:
                raise ValueError("The file is not a PDF, or it is protected.") from exc
        case _:
            raise ValueError("Files of this kind cannot be imported.")
