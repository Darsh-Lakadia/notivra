"""Pages as HTML, for the HTML export and, with a print stylesheet, for PDFs."""

import posixpath
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from html import escape

from app.modules.convert.model import Asset, ExportContext, ExportPage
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
    safe_source,
)

# A heading in a page is one level below the page's title.
_TITLE_LEVEL = 1


@dataclass(frozen=True)
class HtmlOptions:
    # Where a file is, from the page that shows it.
    asset_url: Callable[[ExportPage, Asset], str]
    # Where another page of the export is (by its path in the bundle), from this one.
    page_url: Callable[[ExportPage, str], str]
    # PDFs cannot play videos.
    for_print: bool = False


def relative(source: ExportPage, target_path: str) -> str:
    """A link between files of a bundle."""
    start = posixpath.dirname(source.path) or "."
    return posixpath.relpath(target_path, start)


class _Renderer:
    def __init__(self, context: ExportContext, page: ExportPage, options: HtmlOptions) -> None:
        self._context = context
        self._page = page
        self._options = options

    def blocks(self, nodes: list[Node]) -> str:
        return "".join(self.block(node) for node in nodes)

    def block(self, node: Node) -> str:
        values = attrs(node)
        match node.get("type"):
            case "paragraph":
                return f"<p>{self.inline(children(node))}</p>"
            case "heading":
                level = heading_level(node) + _TITLE_LEVEL
                return f"<h{level}>{self.inline(children(node))}</h{level}>"
            case "bulletList":
                return f"<ul>{self.blocks(children(node))}</ul>"
            case "orderedList":
                start = values.get("start")
                first = f' start="{start}"' if isinstance(start, int) and start != 1 else ""
                return f"<ol{first}>{self.blocks(children(node))}</ol>"
            case "listItem":
                return f"<li>{self.blocks(children(node))}</li>"
            case "taskList":
                return f'<ul class="tasks">{self.blocks(children(node))}</ul>'
            case "taskItem":
                checked = " checked" if values.get("checked") is True else ""
                if self._options.for_print:
                    # PDFs have no form fields to show.
                    mark = "✓" if checked else ""
                    box = f'<span class="box{" done" if checked else ""}">{mark}</span>'
                else:
                    box = f'<input type="checkbox" disabled{checked}>'
                return f'<li class="task">{box}<div>{self.blocks(children(node))}</div></li>'
            case "blockquote":
                return f"<blockquote>{self.blocks(children(node))}</blockquote>"
            case "callout":
                icon = escape(str(values.get("icon") or DEFAULT_CALLOUT_ICON))
                body = self.blocks(children(node))
                icon_html = f'<span class="icon">{icon}</span>'
                return f'<aside class="callout">{icon_html}<div>{body}</div></aside>'
            case "codeBlock":
                language = values.get("language")
                css = f' class="language-{escape(language)}"' if isinstance(language, str) else ""
                code = escape("".join(str(child.get("text", "")) for child in children(node)))
                return f"<pre><code{css}>{code}</code></pre>"
            case "horizontalRule":
                return "<hr>"
            case "details":
                return f"<details open>{self.blocks(children(node))}</details>"
            case "detailsSummary":
                return f"<summary>{self.inline(children(node))}</summary>"
            case "detailsContent":
                return f"<div>{self.blocks(children(node))}</div>"
            case "table":
                return f"<table><tbody>{self.blocks(children(node))}</tbody></table>"
            case "tableRow":
                return f"<tr>{self.blocks(children(node))}</tr>"
            case "tableHeader" | "tableCell" as kind:
                tag = "th" if kind == "tableHeader" else "td"
                span = "".join(
                    f' {name}="{values[name]}"'
                    for name in ("colspan", "rowspan")
                    if isinstance(values.get(name), int) and values[name] > 1
                )
                return f"<{tag}{span}>{self.blocks(children(node))}</{tag}>"
            case "image":
                return self.image(values)
            case "video":
                return self.video(values)
            case "file":
                return self.file(values)
            case "pageLink" | "databaseView":
                link = self.page_link(values.get("id"), block=True)
                kind = "database" if node.get("type") == "databaseView" else "page-link"
                return f'<p class="{kind}">{link}</p>'
            case "doc":
                return self.blocks(children(node))
            case _:
                # Text where a block was expected, from a pasted page, still shows.
                return self.inline([node])

    def inline(self, nodes: list[Node]) -> str:
        return "".join(self.inline_node(node) for node in nodes)

    def inline_node(self, node: Node) -> str:
        values = attrs(node)
        match node.get("type"):
            case "text":
                return self.marked(escape(str(node.get("text", ""))), marks(node))
            case "hardBreak":
                return "<br>"
            case "mention":
                label = escape(str(values.get("label") or "someone"))
                return f'<span class="mention">@{label}</span>'
            case "pageMention":
                return self.page_link(values.get("id"), block=False)
            case _:
                return self.blocks([node]) if node.get("content") else ""

    def marked(self, html: str, applied: list[Node]) -> str:
        for mark in applied:
            values = attrs(mark)
            match mark.get("type"):
                case "bold":
                    html = f"<strong>{html}</strong>"
                case "italic":
                    html = f"<em>{html}</em>"
                case "underline":
                    html = f"<u>{html}</u>"
                case "strike":
                    html = f"<s>{html}</s>"
                case "code":
                    html = f"<code>{html}</code>"
                case "link":
                    if href := safe_link(values.get("href")):
                        html = f'<a href="{escape(href)}">{html}</a>'
                case "textColor":
                    if name := color(values.get("color")):
                        html = f'<span class="color-{name}">{html}</span>'
                case "highlight":
                    if name := color(values.get("color")):
                        html = f'<mark class="background-{name}">{html}</mark>'
                case _:
                    # Comments are not part of what is exported.
                    pass
        return html

    def image(self, values: dict[str, object]) -> str:
        caption = str(values.get("caption") or "")
        asset = self._context.asset(values.get("fileId"))
        if asset is not None:
            source: str | None = self._options.asset_url(self._page, asset)
        else:
            source = None if self._options.for_print else safe_source(values.get("src"))
        width = values.get("width")
        style = f' style="width: {width}%"' if isinstance(width, int | float) and width else ""
        figure = (
            f'<img src="{escape(source)}" alt="{escape(caption)}"{style}>'
            if source
            else f'<span class="missing">{escape(caption or "A picture")}</span>'
        )
        if caption:
            figure += f"<figcaption>{escape(caption)}</figcaption>"
        return f"<figure>{figure}</figure>"

    def video(self, values: dict[str, object]) -> str:
        caption = str(values.get("caption") or "")
        asset = self._context.asset(values.get("fileId"))
        if asset is None or self._options.for_print:
            name = asset.name if asset else (caption or "A video")
            link = self._file_link(asset, f"▶ {name}")
            return f'<p class="file">{link}</p>'
        url = escape(self._options.asset_url(self._page, asset))
        label = f"<figcaption>{escape(caption)}</figcaption>" if caption else ""
        return f'<figure><video controls src="{url}"></video>{label}</figure>'

    def file(self, values: dict[str, object]) -> str:
        asset = self._context.asset(values.get("fileId"))
        name = str(values.get("name") or (asset.name if asset else "A file"))
        return f'<p class="file">{self._file_link(asset, f"📎 {name}")}</p>'

    def _file_link(self, asset: Asset | None, label: str) -> str:
        if asset is None or self._options.for_print:
            return escape(label)
        return f'<a href="{escape(self._options.asset_url(self._page, asset))}">{escape(label)}</a>'

    def page_link(self, page_id: object, *, block: bool) -> str:
        target = id_of(page_id)
        title = escape(self._context.title_of(target))
        path = self._context.path_of(target)
        url = None if path is None else self._options.page_url(self._page, path)
        content = f"📄 {title}" if block else title
        return f'<a href="{escape(url)}">{content}</a>' if url else content


def render_body(context: ExportContext, page: ExportPage, options: HtmlOptions) -> str:
    """The page's title and content."""
    renderer = _Renderer(context, page, options)
    icon = f'<span class="page-icon">{escape(page.icon)}</span> ' if page.icon else ""
    title = escape(page.title or "Untitled")
    return (
        f'<article id="page-{page.id}"><h1>{icon}{title}</h1>'
        f"{renderer.block(page.content)}</article>"
    )


def render_document(title: str, body: str, *, styles: str) -> str:
    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{escape(title or 'Untitled')}</title><style>{styles}</style></head>"
        f"<body>{body}</body></html>"
    )


def render_print(context: ExportContext, options: HtmlOptions, *, styles: str) -> str:
    """All pages in one document, with a cover and contents when there are several."""
    first = context.pages[0]
    parts: list[str] = []
    if len(context.pages) > 1:
        entries = "".join(
            f'<li style="margin-left: {page.depth * 1.25}em">'
            f'<a href="#page-{page.id}">{escape(page.title or "Untitled")}</a></li>'
            for page in context.pages
        )
        parts.append(
            f'<section class="cover"><h1>{escape(first.title or "Untitled")}</h1>'
            f"<p>{datetime.now(UTC).date().isoformat()}</p></section>"
            f'<nav class="contents"><h2>Contents</h2><ol>{entries}</ol></nav>'
        )
    parts.extend(render_body(context, page, options) for page in context.pages)
    return render_document(first.title, "".join(parts), styles=styles)


STYLES = """
:root { color-scheme: light; }
body { margin: 0 auto; max-width: 46rem; padding: 2rem 1.5rem; color: #37352f;
  font: 16px/1.6 ui-sans-serif, -apple-system, "Segoe UI", Helvetica, Arial, sans-serif; }
h1 { font-size: 2.25rem; line-height: 1.2; margin: 0 0 1.5rem; }
h2 { font-size: 1.6rem; margin: 2rem 0 0.5rem; }
h3 { font-size: 1.3rem; margin: 1.5rem 0 0.4rem; }
h4 { font-size: 1.1rem; margin: 1.25rem 0 0.3rem; }
p { margin: 0.35rem 0; }
a { color: inherit; text-decoration-color: rgba(55, 53, 47, 0.4); }
blockquote { margin: 0.5rem 0; padding-left: 0.9rem; border-left: 3px solid currentColor; }
pre { background: #f7f6f3; border-radius: 4px; padding: 1rem; overflow-x: auto;
  font-size: 0.85rem; white-space: pre-wrap; }
code { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }
p code, li code { background: rgba(135, 131, 120, 0.15); border-radius: 3px; padding: 0.1em 0.3em;
  color: #eb5757; font-size: 0.85em; }
hr { border: 0; border-top: 1px solid rgba(55, 53, 47, 0.16); margin: 1rem 0; }
table { border-collapse: collapse; margin: 0.75rem 0; }
th, td { border: 1px solid rgba(55, 53, 47, 0.16); padding: 0.35rem 0.5rem; vertical-align: top;
  text-align: left; }
th { background: #f7f6f3; font-weight: 600; }
figure { margin: 1rem 0; text-align: center; }
img, video { max-width: 100%; border-radius: 4px; }
figcaption { color: rgba(55, 53, 47, 0.65); font-size: 0.875rem; margin-top: 0.35rem; }
.callout { display: flex; gap: 0.6rem; background: #f7f6f3; border-radius: 4px; padding: 1rem;
  margin: 0.5rem 0; }
.callout > div > :first-child { margin-top: 0; }
ul.tasks { list-style: none; padding-left: 0.25rem; }
li.task { display: flex; gap: 0.5rem; align-items: baseline; }
.mention { color: rgba(55, 53, 47, 0.65); font-weight: 500; }
.missing { color: rgba(55, 53, 47, 0.65); font-style: italic; }
.page-icon { margin-right: 0.25rem; }
details > div { padding-left: 1.4rem; }
.color-gray { color: #787774; } .color-brown { color: #9f6b53; } .color-orange { color: #d9730d; }
.color-yellow { color: #cb912f; } .color-green { color: #448361; } .color-blue { color: #337ea9; }
.color-purple { color: #9065b0; } .color-pink { color: #c14c8a; } .color-red { color: #d44c47; }
mark { color: inherit; border-radius: 2px; }
.background-gray { background: #f1f1ef; } .background-brown { background: #f4eeee; }
.background-orange { background: #fbecdd; } .background-yellow { background: #fbf3db; }
.background-green { background: #edf3ec; } .background-blue { background: #e7f3f8; }
.background-purple { background: #f6f3f9; } .background-pink { background: #faf1f5; }
.background-red { background: #fdebec; }
article + article { margin-top: 3rem; padding-top: 2rem; border-top: 1px solid #e9e9e7; }
"""

PRINT_STYLES = (
    STYLES
    + """
@page { size: A4; margin: 2cm 1.8cm;
  @bottom-center { content: counter(page) " / " counter(pages); font-size: 9pt; color: #787774; } }
@page :first { @bottom-center { content: none; } }
body { max-width: none; padding: 0; font-size: 11pt; }
article + article { break-before: page; border: 0; margin: 0; padding: 0; }
h1, h2, h3, h4 { break-after: avoid; }
figure, pre, tr, .callout { break-inside: avoid; }
.cover { height: 24cm; display: flex; flex-direction: column; justify-content: center;
  break-after: page; }
.cover h1 { font-size: 30pt; }
.contents { break-after: page; }
.contents ol { list-style: none; padding: 0; }
.contents a { text-decoration: none; }
.contents a::after { content: leader(".") target-counter(attr(href), page); }
.box { flex: none; width: 0.85em; height: 0.85em; border: 1.5px solid #37352f; border-radius: 3px;
  font-size: 0.8em; line-height: 0.85em; text-align: center; color: #fff; }
.box.done { background: #2383e2; border-color: #2383e2; }
"""
)
