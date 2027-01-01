"""HTML to page content, for imports of HTML, Markdown and Word files.

Only elements that have a meaning in a page are read, into the editor's nodes. Everything else,
scripts and styles first, is left out, so nothing from the file can run in the app.
"""

import base64
import binascii
import re
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any

from app.modules.convert.model import ImportedDocument, ImportedImage
from app.modules.convert.nodes import MAX_HEADING, Node, safe_link, safe_source, walk

# Elements whose content is left out with them.
_DROPPED = frozenset(
    {
        "script", "style", "template", "noscript", "iframe", "object", "embed", "svg", "math",
        "canvas", "audio", "video", "select", "textarea", "button", "head", "nav",
    }
)  # fmt: skip
_VOID = frozenset(
    {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "wbr"}
)
_HEADINGS = {"h1": 1, "h2": 2, "h3": 3, "h4": 4, "h5": 5, "h6": 6}
_MARKS = {
    "strong": "bold",
    "b": "bold",
    "em": "italic",
    "i": "italic",
    "u": "underline",
    "ins": "underline",
    "s": "strike",
    "strike": "strike",
    "del": "strike",
    "code": "code",
    "kbd": "code",
    "mark": "highlight",
}
_LISTS = {"ul", "ol"}
_SPACE = re.compile(r"\s+")
_DATA_URI = re.compile(
    r"^data:(image/(?:png|jpeg|gif|webp));base64,(.*)$", re.IGNORECASE | re.DOTALL
)
_LANGUAGE = re.compile(r"(?:^|\s)(?:language|lang)-([\w+#-]+)")

_MAX_ICON = 8
MAX_NODES = 100_000
MAX_DEPTH = 100
MAX_IMAGES = 200
MAX_IMAGE_BYTES = 20 * 1024 * 1024


@dataclass
class _Element:
    tag: str
    attributes: dict[str, str]
    children: list[_Element | str] = field(default_factory=list)


class _TreeBuilder(HTMLParser):
    """A small DOM. Unclosed tags are closed by their parents, as browsers do."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = _Element("root", {})
        self._stack = [self.root]
        self._skipping = 0
        self.title = ""
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "title":
            self._in_title = True
            return
        if self._skipping or tag in _DROPPED:
            if tag not in _VOID:
                self._skipping += 1
            return
        if len(self._stack) > MAX_DEPTH:
            return
        element = _Element(tag, {name: value or "" for name, value in attrs})
        self._stack[-1].children.append(element)
        if tag not in _VOID:
            self._stack.append(element)

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
            return
        if self._skipping:
            if tag in _DROPPED or tag not in _VOID:
                self._skipping -= 1
            return
        for index in range(len(self._stack) - 1, 0, -1):
            if self._stack[index].tag == tag:
                del self._stack[index:]
                return

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data
        elif not self._skipping:
            self._stack[-1].children.append(data)


class _Converter:
    def __init__(self) -> None:
        self.images: list[ImportedImage] = []
        self.warnings: set[str] = set()
        self._count = 0

    # --- Blocks ---

    def blocks(self, element: _Element) -> list[Node]:
        """Block nodes. Text and inline elements between blocks become paragraphs."""
        result: list[Node] = []
        pending: list[_Element | str] = []

        def flush() -> None:
            if inline := self.inline(pending):
                result.append({"type": "paragraph", "content": inline})
            pending.clear()

        for child in element.children:
            if isinstance(child, str) or not self._is_block(child):
                pending.append(child)
                continue
            flush()
            result.extend(self.block(child))
        flush()
        if self._count > MAX_NODES:
            raise ValueError("The file has too much content.")
        return result

    def _is_block(self, element: _Element) -> bool:
        return element.tag in _BLOCK_TAGS or element.tag in _HEADINGS or element.tag in _LISTS

    def block(self, element: _Element) -> list[Node]:
        self._count += 1
        tag = element.tag
        if tag in _HEADINGS:
            content = self.inline(element.children)
            # Levels are made to fit the editor's at the end.
            node: Node = {"type": "heading", "attrs": {"level": _HEADINGS[tag]}}
            return [{**node, "content": content}] if content else []
        match tag:
            case "p":
                return self.paragraphs(element)
            case "ul" | "ol":
                return [self.list_node(element)]
            case "blockquote":
                return [{"type": "blockquote", "content": self.blocks(element) or _EMPTY}]
            case "pre":
                # Markdown ends code with a line break that is not part of it.
                code = _text(element).removesuffix("\n")
                language = _language(element)
                node = {"type": "codeBlock", "attrs": {"language": language}}
                return [{**node, "content": [{"type": "text", "text": code}]} if code else node]
            case "hr":
                return [{"type": "horizontalRule"}]
            case "table":
                table = self.table(element)
                return [table] if table else []
            case "img":
                image = self.image(element, caption="")
                return [image] if image else []
            case "figure":
                return self.figure(element)
            case "details":
                return [self.details(element)]
            case "li":
                # A list item outside a list.
                return self.blocks(element)
            case _:
                # Containers such as div and section.
                return self.blocks(element)

    def paragraphs(self, element: _Element) -> list[Node]:
        """Pictures in a paragraph, as Markdown makes them, become blocks between its text."""
        result: list[Node] = []
        pending: list[_Element | str] = []

        def flush() -> None:
            if content := self.inline(pending):
                result.append({"type": "paragraph", "content": content})
            pending.clear()

        for child in element.children:
            image = _only_image(child)
            if image is None:
                pending.append(child)
                continue
            flush()
            if node := self.image(image, caption=""):
                result.append(node)
        flush()
        return result

    def list_node(self, element: _Element) -> Node:
        items = [child for child in element.children if isinstance(child, _Element)]
        is_task = bool(items) and all(_checkbox(item) is not None for item in items)
        nodes: list[Node] = []
        for item in items:
            content = self.blocks(_without_checkbox(item)) if item.tag == "li" else self.block(item)
            content = _starts_with_paragraph(content)
            if is_task:
                nodes.append(
                    {"type": "taskItem", "attrs": {"checked": _checkbox(item)}, "content": content}
                )
            else:
                nodes.append({"type": "listItem", "content": content})
        if is_task:
            return {"type": "taskList", "content": nodes}
        if element.tag == "ol":
            start = element.attributes.get("start", "")
            node: Node = {"type": "orderedList", "content": nodes or [_EMPTY_ITEM]}
            if start.isdigit() and int(start) != 1:
                node["attrs"] = {"start": int(start)}
            return node
        return {"type": "bulletList", "content": nodes or [_EMPTY_ITEM]}

    def table(self, element: _Element) -> Node | None:
        rows: list[Node] = []
        for row in _descendants(element, "tr", stop={"table"}):
            cells: list[Node] = []
            for cell in row.children:
                if not isinstance(cell, _Element) or cell.tag not in {"td", "th"}:
                    continue
                attrs: dict[str, Any] = {}
                for name in ("colspan", "rowspan"):
                    value = cell.attributes.get(name, "")
                    if value.isdigit() and int(value) > 1:
                        attrs[name] = int(value)
                node: Node = {
                    "type": "tableHeader" if cell.tag == "th" else "tableCell",
                    "content": _only_paragraphs(self.blocks(cell)) or _EMPTY,
                }
                if attrs:
                    node["attrs"] = attrs
                cells.append(node)
            if cells:
                rows.append({"type": "tableRow", "content": cells})
        return {"type": "table", "content": rows} if rows else None

    def figure(self, element: _Element) -> list[Node]:
        caption_element = next(
            (c for c in element.children if isinstance(c, _Element) and c.tag == "figcaption"), None
        )
        caption = _SPACE.sub(" ", _text(caption_element)).strip() if caption_element else ""
        images = list(_descendants(element, "img"))
        if not images:
            return self.blocks(element)
        return [node for image in images if (node := self.image(image, caption=caption))]

    def image(self, element: _Element, *, caption: str) -> Node | None:
        source = element.attributes.get("src", "")
        caption = (
            caption or element.attributes.get("alt", "") or element.attributes.get("title", "")
        )
        attrs: dict[str, Any] = {"caption": caption}
        if match := _DATA_URI.match(source):
            data = _decode(match[2])
            if data is None or len(data) > MAX_IMAGE_BYTES or len(self.images) >= MAX_IMAGES:
                self.warnings.add("Some pictures were too large, or too many, to bring over.")
                return None
            placeholder = f"image-{len(self.images)}"
            self.images.append(ImportedImage(placeholder, data, match[1].lower()))
            attrs["fileId"] = placeholder
        elif external := safe_source(source):
            attrs["src"] = external
        else:
            self.warnings.add("Pictures that were not inside the file were left out.")
            return None
        return {"type": "image", "attrs": attrs}

    def details(self, element: _Element) -> Node:
        summary = next(
            (c for c in element.children if isinstance(c, _Element) and c.tag == "summary"), None
        )
        rest = _Element("div", {}, [c for c in element.children if c is not summary])
        return {
            "type": "details",
            "content": [
                {
                    "type": "detailsSummary",
                    "content": self.inline(summary.children if summary else []),
                },
                {"type": "detailsContent", "content": self.blocks(rest) or _EMPTY},
            ],
        }

    # --- Inline content ---

    def inline(self, nodes: list[_Element | str], applied: tuple[Node, ...] = ()) -> list[Node]:
        result: list[Node] = []
        for node in nodes:
            if isinstance(node, str):
                text = _SPACE.sub(" ", node)
                if text:
                    result.append(_text_node(text, applied))
                continue
            self._count += 1
            tag = node.tag
            if tag == "br":
                result.append({"type": "hardBreak"})
            elif tag in _MARKS:
                mark: Node = {"type": _MARKS[tag]}
                if tag == "mark":
                    mark["attrs"] = {"color": "yellow"}
                result.extend(self.inline(node.children, (*applied, mark)))
            elif tag == "a" and (href := safe_link(node.attributes.get("href"))):
                link = {"type": "link", "attrs": {"href": href}}
                result.extend(self.inline(node.children, (*applied, link)))
            elif tag == "img":
                self.warnings.add("Pictures inside lines of text were left out.")
            elif tag == "input":
                continue
            else:
                result.extend(self.inline(node.children, applied))
        return _merge_text(result)


_BLOCK_TAGS = frozenset(
    {
        "p", "div", "section", "article", "main", "header", "footer", "aside", "blockquote",
        "pre", "hr", "table", "figure", "img", "details", "li", "dl", "dd", "dt", "body", "html",
        "form", "fieldset", "address", "center",
    }
)  # fmt: skip
_EMPTY: list[Node] = [{"type": "paragraph"}]
_EMPTY_ITEM: Node = {"type": "listItem", "content": [{"type": "paragraph"}]}


def _only_image(node: _Element | str) -> _Element | None:
    """A picture, or a link around one only."""
    if isinstance(node, str):
        return None
    if node.tag == "img":
        return node
    elements = [child for child in node.children if isinstance(child, _Element)]
    texts = [child for child in node.children if isinstance(child, str) and child.strip()]
    if node.tag == "a" and len(elements) == 1 and not texts:
        return _only_image(elements[0])
    return None


def _text_node(text: str, applied: tuple[Node, ...]) -> Node:
    node: Node = {"type": "text", "text": text}
    if applied:
        # The same mark once, the innermost wins.
        unique = {str(mark["type"]): mark for mark in applied}
        node["marks"] = list(unique.values())
    return node


def _merge_text(nodes: list[Node]) -> list[Node]:
    """Neighbors with the same marks become one text, and lines do not start with spaces."""
    merged: list[Node] = []
    for node in nodes:
        previous = merged[-1] if merged else None
        if (
            previous is not None
            and node["type"] == "text"
            and previous["type"] == "text"
            and previous.get("marks") == node.get("marks")
        ):
            previous["text"] = _SPACE.sub(" ", previous["text"] + node["text"])
        else:
            merged.append(dict(node))
    if merged and merged[0]["type"] == "text":
        merged[0]["text"] = merged[0]["text"].lstrip()
    if merged and merged[-1]["type"] == "text":
        merged[-1]["text"] = merged[-1]["text"].rstrip()
    return [node for node in merged if node["type"] != "text" or node["text"]]


def _text(element: _Element | None) -> str:
    if element is None:
        return ""
    return "".join(
        child if isinstance(child, str) else ("\n" if child.tag == "br" else _text(child))
        for child in element.children
    )


def _language(element: _Element) -> str | None:
    for candidate in (element, *_descendants(element, "code")):
        if match := _LANGUAGE.search(candidate.attributes.get("class", "")):
            return match[1].lower()
    return None


def _descendants(
    element: _Element, tag: str, stop: frozenset[str] | set[str] = frozenset()
) -> Iterator[_Element]:
    for child in element.children:
        if not isinstance(child, _Element):
            continue
        if child.tag == tag:
            yield child
        elif child.tag not in stop:
            yield from _descendants(child, tag, stop)


def _checkbox(item: _Element) -> bool | None:
    """Whether a list item is a task: done (True), open (False) or not a task (None)."""
    if item.tag != "li":
        return None
    for child in [item, *_descendants(item, "p")][:2]:
        for grandchild in child.children:
            if isinstance(grandchild, _Element) and grandchild.tag == "input":
                if grandchild.attributes.get("type", "").lower() != "checkbox":
                    return None
                return "checked" in grandchild.attributes
            if isinstance(grandchild, str) and grandchild.strip():
                break
    return None


def _without_checkbox(item: _Element) -> _Element:
    def strip(element: _Element) -> _Element:
        return _Element(
            element.tag,
            element.attributes,
            [
                strip(child) if isinstance(child, _Element) else child
                for child in element.children
                if not (isinstance(child, _Element) and child.tag == "input")
            ],
        )

    return strip(item)


def _starts_with_paragraph(content: list[Node]) -> list[Node]:
    """A list item starts with a paragraph in the editor."""
    if content and content[0]["type"] == "paragraph":
        return content
    return [{"type": "paragraph"}, *content]


def _only_paragraphs(content: list[Node]) -> list[Node]:
    """Table cells hold paragraphs."""
    result: list[Node] = []
    for node in content:
        if node["type"] == "paragraph":
            result.append(node)
        elif node["type"] == "heading":
            result.append({"type": "paragraph", "content": node.get("content", [])})
        elif text := _SPACE.sub(" ", _plain(node)).strip():
            result.append({"type": "paragraph", "content": [{"type": "text", "text": text}]})
    return result


def _plain(node: Node) -> str:
    if node.get("type") == "text":
        return str(node.get("text", ""))
    return " ".join(_plain(child) for child in node.get("content", []))


def _decode(data: str) -> bytes | None:
    try:
        return base64.b64decode(data, validate=False)
    except binascii.Error, ValueError:
        return None


def split_icon(title: str) -> tuple[str | None, str]:
    """An emoji before the title, as exports write it, is the page's icon."""
    first, _, rest = title.partition(" ")
    is_icon = (
        rest
        and len(first) <= _MAX_ICON
        and not any(char.isalnum() for char in first)
        and any(unicodedata.category(char) == "So" for char in first)
    )
    return (first, rest.strip()) if is_icon else (None, title)


def parse_html(html: str, *, fallback_title: str) -> ImportedDocument:
    builder = _TreeBuilder()
    builder.feed(html)
    builder.close()
    converter = _Converter()
    content = converter.blocks(builder.root)
    title = _SPACE.sub(" ", builder.title).strip()
    # A first heading is the title, as in the files that exports make.
    shift = 0
    if content and content[0]["type"] == "heading" and content[0]["attrs"]["level"] == 1:
        heading = content.pop(0)
        title = title or _SPACE.sub(" ", _plain(heading)).strip()
        headings = [node for block in content for node in walk(block) if node["type"] == "heading"]
        # The page's headings were one level below its title.
        shift = 0 if any(node["attrs"]["level"] == 1 for node in headings) else 1
    for block in content:
        for node in walk(block):
            if node["type"] == "heading":
                level = node["attrs"]["level"] - shift
                node["attrs"]["level"] = min(max(level, 1), MAX_HEADING)
    icon, title = split_icon(title or fallback_title)
    return ImportedDocument(
        title=title,
        icon=icon,
        content={"type": "doc", "content": content or _EMPTY},
        images=converter.images,
        warnings=sorted(converter.warnings),
    )
