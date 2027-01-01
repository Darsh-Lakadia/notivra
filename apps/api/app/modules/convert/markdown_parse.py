"""Markdown to page content: CommonMark with tables, task lists and strikethrough, through HTML."""

from markdown_it import MarkdownIt
from mdit_py_plugins.tasklists import tasklists_plugin

from app.modules.convert.html_parse import parse_html
from app.modules.convert.model import ImportedDocument


def parse_markdown(text: str, *, fallback_title: str) -> ImportedDocument:
    # HTML in the file, such as <details>, is read like any other HTML: only what pages have.
    parser = MarkdownIt("commonmark", {"html": True}).enable(["table", "strikethrough"])
    parser.use(tasklists_plugin)
    return parse_html(parser.render(text), fallback_title=fallback_title)
