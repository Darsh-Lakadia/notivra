"""What a comment may contain. Bodies come from the browser, so everything else is dropped."""

import uuid
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

MAX_TEXT = 10_000
MAX_NODES = 2_000
_INLINE = {"text", "hardBreak", "mention", "pageMention"}
_MARKS = {"bold", "italic", "strike", "code", "link"}
_LINK_SCHEMES = {"http", "https", "mailto"}


class InvalidComment(ValueError):
    pass


@dataclass(frozen=True)
class CommentBody:
    body: dict[str, Any]
    text: str
    # People mentioned, in order.
    mentions: list[uuid.UUID]


def clean_body(raw: Any) -> CommentBody:
    """A document of paragraphs. Raises InvalidComment when nothing is left to say."""
    if not isinstance(raw, dict) or raw.get("type") != "doc":
        raise InvalidComment("A comment is a document.")
    paragraphs: list[dict[str, Any]] = []
    lines: list[str] = []
    mentions: list[uuid.UUID] = []
    count = 0
    for block in _children(raw):
        if block.get("type") != "paragraph":
            continue
        content: list[dict[str, Any]] = []
        line: list[str] = []
        for node in _children(block):
            count += 1
            if count > MAX_NODES:
                raise InvalidComment("The comment is too long.")
            cleaned = _clean_inline(node)
            if cleaned is None:
                continue
            content.append(cleaned)
            match cleaned["type"]:
                case "text":
                    line.append(cleaned["text"])
                case "hardBreak":
                    line.append("\n")
                case "mention":
                    line.append(f"@{cleaned['attrs']['label']}")
                    mention = uuid.UUID(cleaned["attrs"]["id"])
                    if mention not in mentions:
                        mentions.append(mention)
                case _:
                    line.append(cleaned["attrs"]["label"] or "page")
        paragraphs.append({"type": "paragraph", **({"content": content} if content else {})})
        lines.append("".join(line))
    text = "\n".join(lines).strip()
    if not text:
        raise InvalidComment("Write something first.")
    if len(text) > MAX_TEXT:
        raise InvalidComment(f"A comment can have at most {MAX_TEXT} characters.")
    return CommentBody({"type": "doc", "content": paragraphs}, text, mentions)


def _children(node: dict[str, Any]) -> list[dict[str, Any]]:
    content = node.get("content")
    return (
        [child for child in content if isinstance(child, dict)] if isinstance(content, list) else []
    )


def _clean_inline(node: dict[str, Any]) -> dict[str, Any] | None:
    kind = node.get("type")
    if kind not in _INLINE:
        return None
    if kind == "text":
        text = node.get("text")
        if not isinstance(text, str) or not text:
            return None
        marks = [mark for raw in node.get("marks") or () if (mark := _clean_mark(raw))]
        return {"type": "text", "text": text, **({"marks": marks} if marks else {})}
    if kind == "hardBreak":
        return {"type": "hardBreak"}
    attrs = node.get("attrs")
    if not isinstance(attrs, dict):
        return None
    try:
        target = str(uuid.UUID(str(attrs.get("id"))))
    except ValueError:
        return None
    label = attrs.get("label")
    return {
        "type": kind,
        "attrs": {"id": target, "label": label[:200] if isinstance(label, str) else ""},
    }


def _clean_mark(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict) or raw.get("type") not in _MARKS:
        return None
    if raw["type"] != "link":
        return {"type": raw["type"]}
    href = (raw.get("attrs") or {}).get("href")
    if not isinstance(href, str) or urlsplit(href).scheme.lower() not in _LINK_SCHEMES:
        return None
    return {"type": "link", "attrs": {"href": href[:2000]}}
