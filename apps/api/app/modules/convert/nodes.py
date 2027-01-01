"""The editor's schema, as far as conversions need it.

The node and mark types are those of `apps/web/src/features/editor/extensions`. A test checks
that every renderer handles each of them.
"""

import re
import uuid
from collections.abc import Iterator
from typing import Any

type Node = dict[str, Any]

NODE_TYPES = frozenset(
    {
        "blockquote",
        "bulletList",
        "callout",
        "codeBlock",
        "databaseView",
        "details",
        "detailsContent",
        "detailsSummary",
        "doc",
        "file",
        "hardBreak",
        "heading",
        "horizontalRule",
        "image",
        "listItem",
        "mention",
        "orderedList",
        "pageLink",
        "pageMention",
        "paragraph",
        "table",
        "tableCell",
        "tableHeader",
        "tableRow",
        "taskItem",
        "taskList",
        "text",
        "video",
    }
)
MARK_TYPES = frozenset(
    {"bold", "code", "comment", "highlight", "italic", "link", "strike", "textColor", "underline"}
)
COLORS = frozenset({"gray", "brown", "orange", "yellow", "green", "blue", "purple", "pink", "red"})
# The editor has three levels of headings.
MAX_HEADING = 3
DEFAULT_CALLOUT_ICON = "💡"

_SAFE_LINK = re.compile(r"^(https?:|mailto:)", re.IGNORECASE)
_SAFE_SOURCE = re.compile(r"^https://", re.IGNORECASE)


def attrs(node: Node) -> dict[str, Any]:
    value = node.get("attrs")
    return value if isinstance(value, dict) else {}


def children(node: Node) -> list[Node]:
    value = node.get("content")
    return [child for child in value if isinstance(child, dict)] if isinstance(value, list) else []


def marks(node: Node) -> list[Node]:
    value = node.get("marks")
    return [mark for mark in value if isinstance(mark, dict)] if isinstance(value, list) else []


def text_of(node: Node) -> str:
    """What a node says, as plain text."""
    match node.get("type"):
        case "text":
            return str(node.get("text", ""))
        case "hardBreak":
            return "\n"
        case "mention":
            return f"@{attrs(node).get('label') or 'someone'}"
        case _:
            return "".join(text_of(child) for child in children(node))


def safe_link(value: object) -> str | None:
    """Links that cannot run anything."""
    return value if isinstance(value, str) and _SAFE_LINK.match(value) else None


def safe_source(value: object) -> str | None:
    """Pictures from other websites, over HTTPS only."""
    return value if isinstance(value, str) and _SAFE_SOURCE.match(value) else None


def id_of(value: object) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(value))
    except ValueError:
        return None


def heading_level(node: Node) -> int:
    level = attrs(node).get("level")
    return min(max(level, 1), MAX_HEADING) if isinstance(level, int) else 1


def color(value: object) -> str | None:
    return value if isinstance(value, str) and value in COLORS else None


def walk(node: Node) -> Iterator[Node]:
    yield node
    for child in children(node):
        yield from walk(child)
