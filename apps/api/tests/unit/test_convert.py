"""Exports and imports of page content, without storage or a database."""

import io
import json
import re
import uuid
import zipfile
from pathlib import Path

import pytest
from docx import Document

from app.modules.convert.docx_parse import parse_docx
from app.modules.convert.export import ExportFormat, export, file_name
from app.modules.convert.html_parse import parse_html, split_icon
from app.modules.convert.imports import parse_import
from app.modules.convert.markdown_parse import parse_markdown
from app.modules.convert.markdown_render import MarkdownOptions, render_markdown
from app.modules.convert.model import Asset, ExportContext, ExportPage
from app.modules.convert.nodes import MARK_TYPES, NODE_TYPES, Node, walk
from app.modules.documents.content import from_prosemirror, read_title, to_prosemirror

EDITOR_TEST = (
    Path(__file__).parents[3] / "web" / "src" / "features" / "editor" / "extensions"
) / "extensions.test.ts"
IMAGE_ID = uuid.UUID("01a28dd5-c262-7634-b59b-7adf84468eb0")
LINKED_ID = uuid.UUID("01a28dd5-c262-7634-b59b-7adf84468eb1")
PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00"
    b"\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\xcf\xc0\xf0\x1f\x00\x05\x00\x01\xff\xa5\xf6"
    b"E@\x00\x00\x00\x00IEND\xaeB`\x82"
)


def text(value: str, *marks: str | Node) -> Node:
    node: Node = {"type": "text", "text": value}
    if marks:
        node["marks"] = [{"type": mark} if isinstance(mark, str) else mark for mark in marks]
    return node


def paragraph(*content: Node) -> Node:
    return {"type": "paragraph", "content": list(content)}


def cell(kind: str, value: str) -> Node:
    return {"type": kind, "content": [paragraph(text(value))]}


# Every node and mark of the editor.
EVERYTHING: Node = {
    "type": "doc",
    "content": [
        {"type": "heading", "attrs": {"level": 1}, "content": [text("Goals")]},
        paragraph(
            text("bold", "bold"),
            text(" italic", "italic"),
            text(" under", "underline"),
            text(" struck", "strike"),
            text(" code", "code"),
            text(" link", {"type": "link", "attrs": {"href": "https://example.com"}}),
            text(" red", {"type": "textColor", "attrs": {"color": "red"}}),
            text(" marked", {"type": "highlight", "attrs": {"color": "yellow"}}),
            text(" noted", {"type": "comment", "attrs": {"threadId": str(uuid.uuid4())}}),
            {"type": "hardBreak"},
            {"type": "mention", "attrs": {"id": str(uuid.uuid4()), "label": "Bob"}},
            {"type": "pageMention", "attrs": {"id": str(LINKED_ID)}},
        ),
        {
            "type": "bulletList",
            "content": [{"type": "listItem", "content": [paragraph(text("item"))]}],
        },
        {
            "type": "orderedList",
            "attrs": {"start": 2},
            "content": [{"type": "listItem", "content": [paragraph(text("second"))]}],
        },
        {
            "type": "taskList",
            "content": [
                {
                    "type": "taskItem",
                    "attrs": {"checked": True},
                    "content": [paragraph(text("done"))],
                }
            ],
        },
        {"type": "blockquote", "content": [paragraph(text("quoted"))]},
        {"type": "callout", "attrs": {"icon": "🔥"}, "content": [paragraph(text("hot"))]},
        {
            "type": "codeBlock",
            "attrs": {"language": "python"},
            "content": [text("print(1)")],
        },
        {"type": "horizontalRule"},
        {
            "type": "details",
            "content": [
                {"type": "detailsSummary", "content": [text("More")]},
                {"type": "detailsContent", "content": [paragraph(text("hidden"))]},
            ],
        },
        {
            "type": "table",
            "content": [
                {
                    "type": "tableRow",
                    "content": [cell("tableHeader", "A"), cell("tableHeader", "B")],
                },
                {"type": "tableRow", "content": [cell("tableCell", "1"), cell("tableCell", "2")]},
            ],
        },
        {"type": "image", "attrs": {"fileId": str(IMAGE_ID), "caption": "Logo", "width": 50}},
        {"type": "video", "attrs": {"fileId": str(uuid.uuid4()), "name": "Demo.mp4"}},
        {"type": "file", "attrs": {"fileId": str(uuid.uuid4()), "name": "Report.pdf"}},
        {"type": "pageLink", "attrs": {"id": str(LINKED_ID)}},
        {"type": "databaseView", "attrs": {"id": str(uuid.uuid4())}},
    ],
}


def context(content: Node = EVERYTHING) -> ExportContext:
    page = ExportPage(uuid.uuid4(), "Plan", "🚀", content, 0, "Plan")
    image = Asset(IMAGE_ID, "logo.png", "image/png", PNG, "files/logo.png")
    return ExportContext([page], {IMAGE_ID: image}, {page.id: "Plan", LINKED_ID: "Roadmap"})


def snapshot(name: str) -> set[str]:
    source = EDITOR_TEST.read_text(encoding="utf-8")
    match = re.search(
        rf"schema\.{name}\)\.sort\(\)\)\.toMatchInlineSnapshot\(`(.*?)`", source, re.S
    )
    assert match is not None
    return set(re.findall(r'"(\w+)"', match[1]))


def test_the_node_and_mark_types_are_those_of_the_editor() -> None:
    assert snapshot("nodes") == NODE_TYPES
    assert snapshot("marks") == MARK_TYPES


def test_the_test_document_has_every_node_and_mark() -> None:
    nodes = list(walk(EVERYTHING))
    assert {node["type"] for node in nodes} == NODE_TYPES
    assert {mark["type"] for node in nodes for mark in node.get("marks", [])} == MARK_TYPES


@pytest.mark.parametrize(
    "export_format", [ExportFormat.MARKDOWN, ExportFormat.HTML, ExportFormat.DOCX]
)
def test_every_format_shows_the_content(export_format: ExportFormat) -> None:
    result = export(context(), export_format, lambda _html, _context: b"")
    if export_format is ExportFormat.DOCX:
        document = Document(io.BytesIO(result.data))
        shown = "\n".join(paragraph.text for paragraph in document.paragraphs)
        shown += "".join(c.text for table in document.tables for c in table._cells)
        assert document.inline_shapes
    else:
        assert result.name == "Plan.zip"
        with zipfile.ZipFile(io.BytesIO(result.data)) as archive:
            assert archive.read("files/logo.png") == PNG
            shown = archive.read(
                f"Plan.{'md' if export_format is ExportFormat.MARKDOWN else 'html'}"
            ).decode()
    for words in (
        "Goals",
        "bold",
        "second",
        "quoted",
        "hot",
        "print(1)",
        "More",
        "Roadmap",
        "@Bob",
    ):
        assert words in shown, (export_format, words)


def test_html_has_no_scripts_or_unsafe_links() -> None:
    content = {
        "type": "doc",
        "content": [
            paragraph(
                text("<script>alert(1)</script>"),
                text("x", {"type": "link", "attrs": {"href": "javascript:alert(1)"}}),
            ),
            {"type": "image", "attrs": {"src": "http://tracker.example/pixel.png"}},
        ],
    }
    without_files = context(content)
    without_files.assets.clear()
    html = export(without_files, ExportFormat.HTML, lambda *_: b"").data.decode()
    assert "<script>" not in html
    assert "javascript:" not in html
    assert "tracker.example" not in html


def test_markdown_round_trip_keeps_the_structure() -> None:
    content = {
        "type": "doc",
        "content": [
            {"type": "heading", "attrs": {"level": 2}, "content": [text("Sub")]},
            paragraph(text("Ship "), text("fast", "bold"), text(" now")),
            {
                "type": "bulletList",
                "content": [{"type": "listItem", "content": [paragraph(text("one"))]}],
            },
            {
                "type": "taskList",
                "content": [
                    {
                        "type": "taskItem",
                        "attrs": {"checked": False},
                        "content": [paragraph(text("open"))],
                    }
                ],
            },
            {"type": "codeBlock", "attrs": {"language": "js"}, "content": [text("a = 1")]},
        ],
    }
    page = context(content).pages[0]
    options = MarkdownOptions(lambda _page, asset: asset.path, lambda _page, path: path)
    markdown = render_markdown(context(content), page, options)

    again = parse_markdown(markdown, fallback_title="x")

    assert (again.title, again.icon) == ("Plan", "🚀")
    assert again.content == content


def test_html_import_keeps_only_what_pages_have() -> None:
    html = """<html><head><title>Notes</title><style>p{}</style></head><body>
    <h2 onclick="steal()">Intro</h2><p>Hello <b>world</b><script>alert(1)</script></p>
    <iframe src="https://example.com"></iframe>
    <p><a href="javascript:alert(1)">bad</a> <a href="https://example.com">good</a></p>
    <ul><li><input type="checkbox" checked> done</li></ul>
    <table><tr><th>A</th></tr><tr><td>1</td></tr></table>
    <img src="http://example.com/a.png"></body></html>"""

    document = parse_html(html, fallback_title="x")

    serialized = json.dumps(document.content)
    assert document.title == "Notes"
    assert "alert" not in serialized
    assert "steal" not in serialized
    assert "javascript" not in serialized
    assert "https://example.com" in serialized
    assert [node["type"] for node in document.content["content"]] == [
        "heading",
        "paragraph",
        "paragraph",
        "taskList",
        "table",
    ]
    assert document.warnings == ["Pictures that were not inside the file were left out."]


def test_word_documents_round_trip() -> None:
    exported = export(context(), ExportFormat.DOCX, lambda *_: b"").data

    document = parse_docx(exported, fallback_title="x")

    types = {node["type"] for node in walk(document.content)}
    assert document.title == "Plan"
    assert {"heading", "paragraph", "table", "image"} <= types
    assert len(document.images) == 1


def test_unreadable_files_fail_with_a_message() -> None:
    with pytest.raises(ValueError, match="not a Word document"):
        parse_import(b"not a zip", "docx", "x")
    with pytest.raises(ValueError, match="not a PDF"):
        parse_import(b"%PDF-broken", "pdf", "x")
    with pytest.raises(ValueError, match="UTF-8"):
        parse_import(b"\xff\xfe\x00bad", "markdown", "x")


def test_imported_content_becomes_a_document() -> None:
    content = parse_markdown("# Title\n\nSome **text**", fallback_title="x").content

    document = from_prosemirror("Title", content)

    assert read_title(document) == "Title"
    assert to_prosemirror(document) == content


@pytest.mark.parametrize(
    ("title", "expected"),
    [("🚀 Plan", ("🚀", "Plan")), ("Plan", (None, "Plan")), ("A1 Plan", (None, "A1 Plan"))],
)
def test_icons_before_titles(title: str, expected: tuple[str | None, str]) -> None:
    assert split_icon(title) == expected


def test_file_names_work_everywhere() -> None:
    assert file_name('a/b:c*?"<>|.') == "a b c"
    assert file_name("   ") == "Untitled"
    assert len(file_name("x" * 300)) <= 80
