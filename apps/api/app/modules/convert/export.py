"""One export: the pages in a format, as one file or a ZIP bundle."""

import io
import json
import posixpath
import re
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from app.modules.convert.docx_render import render_docx
from app.modules.convert.html_render import (
    PRINT_STYLES,
    STYLES,
    HtmlOptions,
    relative,
    render_body,
    render_document,
    render_print,
)
from app.modules.convert.markdown_render import MarkdownOptions, render_markdown
from app.modules.convert.model import Asset, ExportContext, ExportPage

_UNSAFE_NAME = re.compile(r'[\x00-\x1f<>:"/\\|?*]+')
_MAX_NAME = 80


class ExportFormat(StrEnum):
    PDF = "pdf"
    DOCX = "docx"
    MARKDOWN = "markdown"
    HTML = "html"
    JSON = "json"


@dataclass(frozen=True)
class ExportResult:
    name: str
    content_type: str
    data: bytes


_EXTENSIONS = {
    ExportFormat.PDF: ("pdf", "application/pdf"),
    ExportFormat.DOCX: (
        "docx",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ),
    ExportFormat.MARKDOWN: ("md", "text/markdown; charset=utf-8"),
    ExportFormat.HTML: ("html", "text/html; charset=utf-8"),
    ExportFormat.JSON: ("json", "application/json"),
}
_ZIP = "application/zip"


def file_name(title: str) -> str:
    """A name that every system accepts."""
    name = _UNSAFE_NAME.sub(" ", title).strip(" .")[:_MAX_NAME].strip(" .")
    return name or "Untitled"


def export(
    context: ExportContext,
    export_format: ExportFormat,
    render_pdf: Callable[[str, ExportContext], bytes],
) -> ExportResult:
    """`render_pdf` turns print HTML into a PDF. It is passed in, as it needs system libraries."""
    first = context.pages[0]
    extension, content_type = _EXTENSIONS[export_format]
    name = file_name(first.title)
    match export_format:
        case ExportFormat.PDF:
            options = HtmlOptions(
                asset_url=lambda _page, asset: f"asset:{asset.id}",
                page_url=lambda _page, path: f"#page-{_page_id_at(context, path)}",
                for_print=True,
            )
            html = render_print(context, options, styles=PRINT_STYLES)
            return ExportResult(f"{name}.pdf", content_type, render_pdf(html, context))
        case ExportFormat.DOCX:
            return ExportResult(f"{name}.docx", content_type, render_docx(context))
        case ExportFormat.JSON:
            data = json.dumps(_json(context), ensure_ascii=False, indent=2).encode()
            return ExportResult(f"{name}.json", content_type, data)
        case ExportFormat.MARKDOWN | ExportFormat.HTML:
            files = _bundle_files(context, export_format, extension)
            if len(files) == 1:
                [(path, data)] = files.items()
                return ExportResult(posixpath.basename(path), content_type, data)
            return ExportResult(f"{name}.zip", _ZIP, _zip(files))


def _page_id_at(context: ExportContext, path: str) -> str:
    return next((str(page.id) for page in context.pages if page.path == path), "")


def _bundle_files(
    context: ExportContext, export_format: ExportFormat, extension: str
) -> dict[str, bytes]:
    def asset_url(page: ExportPage, asset: Asset) -> str:
        return relative(page, asset.path)

    def page_url(page: ExportPage, path: str) -> str:
        return relative(page, f"{path}.{extension}")

    files: dict[str, bytes] = {}
    for page in context.pages:
        if export_format == ExportFormat.MARKDOWN:
            text = render_markdown(context, page, MarkdownOptions(asset_url, page_url))
        else:
            options = HtmlOptions(asset_url=asset_url, page_url=page_url)
            text = render_document(page.title, render_body(context, page, options), styles=STYLES)
        files[f"{page.path}.{extension}"] = text.encode()
    for asset in context.assets.values():
        files[asset.path] = asset.data
    return files


def _zip(files: dict[str, bytes]) -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for path, data in files.items():
            archive.writestr(path, data)
    return output.getvalue()


def _json(context: ExportContext) -> dict[str, Any]:
    return {
        "version": 1,
        "pages": [
            {
                "id": str(page.id),
                "title": page.title,
                "icon": page.icon,
                "depth": page.depth,
                "content": page.content,
            }
            for page in context.pages
        ],
    }
