"""Pages as a Word document, made with python-docx.

Every page starts on a new page, with its title. Pictures are inside the document; videos and
other files appear by name, as Word cannot hold them.
"""

import io
from typing import Any

from docx import Document
from docx.document import Document as WordDocument
from docx.enum.text import WD_BREAK, WD_COLOR_INDEX
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from docx.table import _Cell
from docx.text.paragraph import Paragraph
from docx.text.run import Run
from PIL import Image, UnidentifiedImageError

from app.modules.convert.model import ExportContext
from app.modules.convert.nodes import (
    DEFAULT_CALLOUT_ICON,
    Node,
    attrs,
    children,
    color,
    heading_level,
    id_of,
    marks,
    safe_link,
    text_of,
)

# Word knows these picture formats. Others are converted to PNG first.
_WORD_PICTURES = {"image/png", "image/jpeg", "image/gif", "image/bmp", "image/tiff"}
_PICTURE_FORMATS = ("PNG", "JPEG", "GIF", "WEBP", "AVIF", "BMP", "TIFF")
_FULL_WIDTH = 6.0
_MONOSPACE = "Consolas"
# The editor's text colors and highlights, as Word has them.
_TEXT_COLORS = {
    "gray": "787774",
    "brown": "9F6B53",
    "orange": "D9730D",
    "yellow": "CB912F",
    "green": "448361",
    "blue": "337EA9",
    "purple": "9065B0",
    "pink": "C14C8A",
    "red": "D44C47",
}
_HIGHLIGHTS = {
    "gray": WD_COLOR_INDEX.GRAY_25,
    "brown": WD_COLOR_INDEX.DARK_YELLOW,
    "orange": WD_COLOR_INDEX.YELLOW,
    "yellow": WD_COLOR_INDEX.YELLOW,
    "green": WD_COLOR_INDEX.BRIGHT_GREEN,
    "blue": WD_COLOR_INDEX.TURQUOISE,
    "purple": WD_COLOR_INDEX.VIOLET,
    "pink": WD_COLOR_INDEX.PINK,
    "red": WD_COLOR_INDEX.RED,
}
_LIST_LEVELS = 3


type Container = WordDocument | _Cell


class _Writer:
    def __init__(self, document: WordDocument, context: ExportContext) -> None:
        self._document = document
        self._context = context
        self._style_ids: dict[str, str] = {}

    def paragraph(self, target: Container, style: str) -> Paragraph:
        """A paragraph with a style. python-docx looks a style up by name through all styles on
        every assignment, which made long documents take minutes, so the ID is looked up once."""
        if style not in self._style_ids:
            self._style_ids[style] = self._document.styles[style].style_id
        paragraph = target.add_paragraph()
        paragraph._p.get_or_add_pPr().style = self._style_ids[style]
        return paragraph

    def blocks(self, target: Container, nodes: list[Node], *, depth: int = 0) -> None:
        for node in nodes:
            self.block(target, node, depth=depth)

    def block(self, target: Container, node: Node, *, depth: int = 0) -> None:
        values = attrs(node)
        match node.get("type"):
            case "paragraph":
                self.inline(target.add_paragraph(), children(node))
            case "heading":
                level = heading_level(node)
                self.inline(self.paragraph(target, f"Heading {level}"), children(node))
            case "bulletList" | "orderedList" | "taskList" as kind:
                self.list_block(target, node, kind, depth)
            case "blockquote":
                for child in children(node):
                    self.inline(self.paragraph(target, "Quote"), children(child))
            case "callout":
                icon = str(values.get("icon") or DEFAULT_CALLOUT_ICON)
                for index, child in enumerate(children(node)):
                    paragraph = self.paragraph(target, "Intense Quote")
                    if index == 0:
                        paragraph.add_run(f"{icon} ")
                    self.inline(paragraph, children(child))
            case "codeBlock":
                code = "".join(str(child.get("text", "")) for child in children(node))
                paragraph = target.add_paragraph()
                for index, line in enumerate(code.split("\n")):
                    if index:
                        paragraph.add_run().add_break()
                    run = paragraph.add_run(line)
                    run.font.name = _MONOSPACE
                    run.font.size = Pt(9.5)
            case "horizontalRule":
                _bottom_border(target.add_paragraph())
            case "details":
                summary, *rest = children(node) or [{}]
                self.inline(self.paragraph(target, "Heading 4"), children(summary))
                self.blocks(target, rest, depth=depth)
            case "detailsContent" | "doc":
                self.blocks(target, children(node), depth=depth)
            case "table":
                self.table(target, node)
            case "image":
                self.image(target, values)
            case "video" | "file":
                asset = self._context.asset(values.get("fileId"))
                name = str(values.get("name") or (asset.name if asset else "") or "A file")
                icon = "▶" if node.get("type") == "video" else "📎"
                target.add_paragraph(f"{icon} {name}")
            case "pageLink" | "databaseView":
                title = self._context.title_of(id_of(values.get("id")))
                target.add_paragraph(f"📄 {title}")
            case _:
                self.inline(target.add_paragraph(), [node])

    def list_block(self, target: Container, node: Node, kind: str, depth: int) -> None:
        level = min(depth, _LIST_LEVELS - 1)
        style = "List Number" if kind == "orderedList" else "List Bullet"
        style = style if level == 0 else f"{style} {level + 1}"
        for item in children(node):
            first, *rest = children(item) or [{"type": "paragraph"}]
            paragraph = self.paragraph(target, style)
            if item.get("type") == "taskItem":
                paragraph.add_run("☑ " if attrs(item).get("checked") is True else "☐ ")
            self.inline(paragraph, children(first) if first.get("type") == "paragraph" else [])
            if first.get("type") != "paragraph":
                rest = [first, *rest]
            for child in rest:
                if child.get("type") in {"bulletList", "orderedList", "taskList"}:
                    self.list_block(target, child, str(child.get("type")), depth + 1)
                else:
                    self.block(target, child, depth=depth + 1)

    def table(self, target: Container, node: Node) -> None:
        rows = [row for row in children(node) if row.get("type") == "tableRow"]
        width = max((len(children(row)) for row in rows), default=0)
        if not rows or width == 0:
            return
        table = target.add_table(rows=len(rows), cols=width)
        table.style = "Table Grid"
        for row_index, row in enumerate(rows):
            for column, cell_node in enumerate(children(row)):
                cell = table.cell(row_index, column)
                # A new cell has an empty paragraph, which the content replaces.
                cell._element.remove(cell.paragraphs[0]._element)
                self.blocks(cell, children(cell_node))
                if not cell.paragraphs:
                    cell.add_paragraph()
                if cell_node.get("type") == "tableHeader":
                    for paragraph in cell.paragraphs:
                        for run in paragraph.runs:
                            run.bold = True

    def image(self, target: Container, values: dict[str, Any]) -> None:
        caption = str(values.get("caption") or "")
        asset = self._context.asset(values.get("fileId"))
        picture = _word_picture(asset.data, asset.content_type) if asset else None
        if picture is None:
            if caption:
                target.add_paragraph(caption)
            return
        width = values.get("width")
        inches = _FULL_WIDTH * (width / 100 if isinstance(width, int | float) and width else 1)
        target.add_paragraph().add_run().add_picture(io.BytesIO(picture), width=Inches(inches))
        if caption:
            self.paragraph(target, "Caption").add_run(caption)

    def inline(self, paragraph: Paragraph, nodes: list[Node]) -> None:
        for node in nodes:
            values = attrs(node)
            match node.get("type"):
                case "text":
                    self.text(paragraph, str(node.get("text", "")), marks(node))
                case "hardBreak":
                    paragraph.add_run().add_break(WD_BREAK.LINE)
                case "mention":
                    run = paragraph.add_run(f"@{values.get('label') or 'someone'}")
                    run.bold = True
                case "pageMention":
                    paragraph.add_run(
                        self._context.title_of(id_of(values.get("id")))
                    ).underline = True
                case _:
                    paragraph.add_run(text_of(node))

    def text(self, paragraph: Paragraph, text: str, applied: list[Node]) -> None:
        names = {str(mark.get("type")): attrs(mark) for mark in applied}
        href = safe_link(names["link"].get("href")) if "link" in names else None
        run = _hyperlink_run(paragraph, href, text) if href else paragraph.add_run(text)
        # Only what applies: each property set, even to None, adds XML to the run.
        if "bold" in names:
            run.bold = True
        if "italic" in names:
            run.italic = True
        if "underline" in names or href is not None:
            run.underline = True
        if "strike" in names:
            run.font.strike = True
        if "code" in names:
            run.font.name = _MONOSPACE
        if name := color(names.get("textColor", {}).get("color")):
            run.font.color.rgb = RGBColor.from_string(_TEXT_COLORS[name])
        if name := color(names.get("highlight", {}).get("color")):
            run.font.highlight_color = _HIGHLIGHTS[name]


def _hyperlink_run(paragraph: Paragraph, href: str, text: str) -> Run:
    """python-docx has no hyperlinks of its own."""
    relation = paragraph.part.relate_to(href, RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), relation)
    element = OxmlElement("w:r")
    link.append(element)
    paragraph._p.append(link)
    run = Run(element, paragraph)
    run.text = text
    run.font.color.rgb = RGBColor.from_string("337EA9")
    return run


def _bottom_border(paragraph: Paragraph) -> None:
    properties = paragraph._p.get_or_add_pPr()
    borders = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    for name, value in (
        ("w:val", "single"),
        ("w:sz", "6"),
        ("w:space", "1"),
        ("w:color", "D3D1CB"),
    ):
        bottom.set(qn(name), value)
    borders.append(bottom)
    properties.append(borders)


def _word_picture(data: bytes, content_type: str) -> bytes | None:
    if content_type in _WORD_PICTURES:
        return data
    try:
        with Image.open(io.BytesIO(data), formats=_PICTURE_FORMATS) as image:
            output = io.BytesIO()
            image.save(output, format="PNG")
            return output.getvalue()
    except UnidentifiedImageError, OSError:
        return None


def render_docx(context: ExportContext) -> bytes:
    document = Document()
    document.core_properties.title = context.pages[0].title or "Untitled"
    writer = _Writer(document, context)
    for index, page in enumerate(context.pages):
        if index:
            document.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
        icon = f"{page.icon} " if page.icon else ""
        document.add_paragraph(f"{icon}{page.title or 'Untitled'}", style="Title")
        writer.block(document, page.content)
    output = io.BytesIO()
    document.save(output)
    return output.getvalue()
