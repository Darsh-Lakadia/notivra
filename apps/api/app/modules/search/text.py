"""The words of a page, for the search index."""

from collections.abc import Iterator
from typing import Any

# About 2,000 words: each chunk stays far below PostgreSQL's limit of 1 MB per tsvector, and below
# its 16,383 word positions, however long the page is.
CHUNK_WORDS = 2000
# A page of 3 MB of text is about 500,000 words. Anything after that is not searchable.
MAX_WORDS = 600_000

# Attributes that hold text people would search for.
_TEXT_ATTRIBUTES = {"mention": "label", "image": "caption", "video": "caption", "file": "name"}


def blocks_of(snapshot: dict[str, Any]) -> list[str]:
    """The text of each block, in order. Inline content of a block is joined."""
    blocks: list[str] = []
    _collect(snapshot, blocks)
    return [block for block in blocks if block]


def _collect(node: dict[str, Any], blocks: list[str]) -> None:
    children = node.get("content", ())
    if any(child.get("type") == "text" or child.get("type") == "mention" for child in children):
        blocks.append(" ".join(_inline(children)).strip())
        return
    attribute = _TEXT_ATTRIBUTES.get(node.get("type", ""))
    if attribute and isinstance(text := node.get("attrs", {}).get(attribute), str):
        blocks.append(text.strip())
    for child in children:
        _collect(child, blocks)


def _inline(children: list[dict[str, Any]]) -> Iterator[str]:
    for child in children:
        if child.get("type") == "text" and isinstance(child.get("text"), str):
            yield child["text"]
        elif child.get("type") == "mention" and isinstance(
            label := child.get("attrs", {}).get("label"), str
        ):
            yield label


def chunks_of(blocks: list[str], *, size: int = CHUNK_WORDS) -> list[str]:
    """Blocks grouped into chunks of about `size` words. A block longer than that is split."""
    chunks: list[str] = []
    current: list[str] = []
    count = total = 0
    for block in blocks:
        words = block.split()
        while words and total < MAX_WORDS:
            room = min(size - count, MAX_WORDS - total)
            part, words = words[:room], words[room:]
            current.append(" ".join(part))
            count += len(part)
            total += len(part)
            if count >= size:
                chunks.append("\n".join(current))
                current, count = [], 0
    if current:
        chunks.append("\n".join(current))
    return chunks
