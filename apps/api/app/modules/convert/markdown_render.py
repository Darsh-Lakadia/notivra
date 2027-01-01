"""Pages as Markdown, in the GitHub flavor: tables, task lists and strikethrough.

What Markdown cannot say, such as colors and underlines, is left out. Toggles become HTML
`<details>`, which GitHub and most editors show.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass

from app.modules.convert.model import Asset, ExportContext, ExportPage
from app.modules.convert.nodes import (
    DEFAULT_CALLOUT_ICON,
    Node,
    attrs,
    children,
    heading_level,
    id_of,
    marks,
    safe_link,
    safe_source,
    text_of,
)

_SPECIAL = re.compile(r"([\\`*_\[\]<>|~])")
_LINE_START = re.compile(r"^(\s*)([#+\-=]|\d+[.)])", re.MULTILINE)
# Marks in the order they are written around text, outermost first.
_MARK_ORDER = ("link", "bold", "italic", "strike", "code")
_LISTS = frozenset({"bulletList", "orderedList", "taskList"})


@dataclass(frozen=True)
class MarkdownOptions:
    asset_url: Callable[[ExportPage, Asset], str]
    page_url: Callable[[ExportPage, str], str]


def escape(text: str) -> str:
    return _LINE_START.sub(r"\1\\\2", _SPECIAL.sub(r"\\\1", text))


def _indent(text: str, prefix: str, first: str | None = None) -> str:
    lines = text.split("\n")
    head = (first if first is not None else prefix) + lines[0]
    return "\n".join([head, *(prefix + line if line else line for line in lines[1:])])


class _Renderer:
    def __init__(self, context: ExportContext, page: ExportPage, options: MarkdownOptions) -> None:
        self._context = context
        self._page = page
        self._options = options

    def blocks(self, nodes: list[Node], *, tight: bool = False) -> str:
        separator = "\n" if tight else "\n\n"
        parts: list[str] = []
        previous: object = None
        for node in nodes:
            text = self.block(node)
            if text == "":
                continue
            # Two lists in a row would be read as one.
            if previous in _LISTS and node.get("type") in _LISTS:
                parts.append("<!-- -->")
            parts.append(text)
            previous = node.get("type")
        return separator.join(parts)

    def block(self, node: Node) -> str:
        values = attrs(node)
        match node.get("type"):
            case "paragraph":
                return self.inline(children(node))
            case "heading":
                return f"{'#' * (heading_level(node) + 1)} {self.inline(children(node))}"
            case "bulletList":
                return self.blocks(children(node), tight=True)
            case "orderedList":
                start = values.get("start")
                number = start if isinstance(start, int) else 1
                return "\n".join(
                    self.list_item(item, f"{number + index}. ")
                    for index, item in enumerate(children(node))
                )
            case "listItem":
                return self.list_item(node, "- ")
            case "taskList":
                return self.blocks(children(node), tight=True)
            case "taskItem":
                box = "[x]" if values.get("checked") is True else "[ ]"
                return self.list_item(node, f"- {box} ")
            case "blockquote":
                return _indent(self.blocks(children(node)), "> ")
            case "callout":
                icon = str(values.get("icon") or DEFAULT_CALLOUT_ICON)
                return _indent(self.blocks(children(node)), "> ", f"> {icon} ")
            case "codeBlock":
                language = values.get("language")
                code = "".join(str(child.get("text", "")) for child in children(node))
                fence = "~~~" if "```" in code else "```"
                name = language if isinstance(language, str) and language != "plaintext" else ""
                return f"{fence}{name}\n{code}\n{fence}"
            case "horizontalRule":
                return "---"
            case "details":
                summary, *rest = children(node) or [{}]
                body = self.blocks(rest)
                return (
                    f"<details>\n<summary>{self.inline(children(summary))}</summary>\n\n"
                    f"{body}\n\n</details>"
                )
            case "detailsContent":
                return self.blocks(children(node))
            case "table":
                return self.table(node)
            case "image":
                return self.image(values)
            case "video" | "file":
                return self.file(values, video=node.get("type") == "video")
            case "pageLink" | "databaseView":
                return self.page_link(values.get("id"), block=True)
            case "doc":
                return self.blocks(children(node))
            case _:
                # detailsSummary is part of details; table parts are part of the table.
                return self.inline([node])

    def list_item(self, node: Node, marker: str) -> str:
        content = self.blocks(children(node))
        return _indent(content, " " * len(marker), marker)

    def table(self, node: Node) -> str:
        rows = [
            [self.cell(cell) for cell in children(row)]
            for row in children(node)
            if row.get("type") == "tableRow"
        ]
        if not rows:
            return ""
        width = max(len(row) for row in rows)
        rows = [row + [""] * (width - len(row)) for row in rows]
        lines = [
            "| " + " | ".join(rows[0]) + " |",
            "|" + "|".join(" --- " for _ in range(width)) + "|",
            *("| " + " | ".join(row) + " |" for row in rows[1:]),
        ]
        return "\n".join(lines)

    def cell(self, node: Node) -> str:
        # A cell has one line in Markdown.
        parts = [self.inline(children(block)) for block in children(node)]
        return "<br>".join(part for part in parts if part).replace("\n", "<br>")

    def inline(self, nodes: list[Node]) -> str:
        return "".join(self.inline_node(node) for node in nodes)

    def inline_node(self, node: Node) -> str:
        values = attrs(node)
        match node.get("type"):
            case "text":
                return self.marked(str(node.get("text", "")), marks(node))
            case "hardBreak":
                return "\\\n"
            case "mention":
                return escape(f"@{values.get('label') or 'someone'}")
            case "pageMention":
                return self.page_link(values.get("id"), block=False)
            case _:
                return escape(text_of(node))

    def marked(self, text: str, applied: list[Node]) -> str:
        names = {str(mark.get("type")): attrs(mark) for mark in applied}
        if "code" in names:
            fence = "``" if "`" in text else "`"
            result = f"{fence}{text}{fence}"
        else:
            result = escape(text)
        # Markers must touch the text, so spaces at the edges go outside.
        stripped = result.strip()
        if not stripped:
            return result
        lead = result[: len(result) - len(result.lstrip())]
        trail = result[len(result.rstrip()) :]
        for name in reversed(_MARK_ORDER):
            if name not in names or name == "code":
                continue
            match name:
                case "bold":
                    stripped = f"**{stripped}**"
                case "italic":
                    stripped = f"*{stripped}*"
                case "strike":
                    stripped = f"~~{stripped}~~"
                case "link":
                    if href := safe_link(names[name].get("href")):
                        stripped = f"[{stripped}](<{href}>)"
        return f"{lead}{stripped}{trail}"

    def image(self, values: dict[str, object]) -> str:
        caption = str(values.get("caption") or "")
        asset = self._context.asset(values.get("fileId"))
        source = (
            self._options.asset_url(self._page, asset) if asset else safe_source(values.get("src"))
        )
        if source is None:
            return escape(caption) if caption else ""
        return f"![{escape(caption)}](<{source}>)"

    def file(self, values: dict[str, object], *, video: bool) -> str:
        asset = self._context.asset(values.get("fileId"))
        name = str(values.get("name") or (asset.name if asset else ""))
        name = name or str(values.get("caption") or ("A video" if video else "A file"))
        label = escape(f"{'▶' if video else '📎'} {name}")
        if asset is None:
            return label
        return f"[{label}](<{self._options.asset_url(self._page, asset)}>)"

    def page_link(self, page_id: object, *, block: bool) -> str:
        target = id_of(page_id)
        title = escape(self._context.title_of(target))
        label = f"📄 {title}" if block else title
        path = self._context.path_of(target)
        return label if path is None else f"[{label}](<{self._options.page_url(self._page, path)}>)"


def render_markdown(context: ExportContext, page: ExportPage, options: MarkdownOptions) -> str:
    icon = f"{page.icon} " if page.icon else ""
    title = f"# {icon}{escape(page.title or 'Untitled')}"
    body = _Renderer(context, page, options).block(page.content)
    return f"{title}\n\n{body}\n" if body else f"{title}\n"
