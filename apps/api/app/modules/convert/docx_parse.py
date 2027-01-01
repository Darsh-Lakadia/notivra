"""Word documents to page content, through the HTML that mammoth makes of them."""

import io

import mammoth

from app.modules.convert.html_parse import parse_html
from app.modules.convert.model import ImportedDocument

# Word's own title style becomes the page's title.
_STYLE_MAP = "p[style-name='Title'] => h1:fresh\np[style-name='Subtitle'] => h2:fresh"


def parse_docx(data: bytes, *, fallback_title: str) -> ImportedDocument:
    result = mammoth.convert_to_html(io.BytesIO(data), style_map=_STYLE_MAP)
    document = parse_html(str(result.value), fallback_title=fallback_title)
    if result.messages:
        document.warnings.append("Some formatting of the Word document was not brought over.")
    return document
