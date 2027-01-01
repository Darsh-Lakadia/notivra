"""Reading and changing Yjs documents on the server.

Nothing here knows the editor's schema, except which nodes point to something else.
"""

import uuid
from collections.abc import Iterable, Iterator
from typing import Any, cast

from pycrdt import Doc, Text, XmlElement, XmlFragment, XmlText, merge_updates

CONTENT = "default"
TITLE = "title"
EMPTY_UPDATE = b"\x00\x00"

# Node type -> what it points to, and the attribute with the ID.
_REFERENCES = {
    "mention": ("user", "id"),
    "pageMention": ("page", "id"),
    "pageLink": ("page", "id"),
    "databaseView": ("page", "id"),
    "image": ("file", "fileId"),
    "video": ("file", "fileId"),
    "file": ("file", "fileId"),
}

type Reference = tuple[str, uuid.UUID]


def load_document(state: bytes, updates: Iterable[bytes] = ()) -> Doc[Any]:
    document: Doc[Any] = Doc()
    document.apply_update(merge_updates(state, *updates))
    return document


def new_state(title: str) -> bytes:
    """The state of a document that has a title only."""
    if not title:
        return EMPTY_UPDATE
    document: Doc[Any] = Doc()
    document.get(TITLE, type=Text).insert(0, title)
    return document.get_update()


def read_title(document: Doc[Any]) -> str:
    """As one line that PostgreSQL can store."""
    title = str(document.get(TITLE, type=Text))
    return " ".join(title.replace("\x00", "").splitlines())


def replace_title(document: Doc[Any], title: str) -> bytes | None:
    """Return the update that does it, or None when nothing changes."""
    text = document.get(TITLE, type=Text)
    if str(text) == title:
        return None
    before = document.get_state()
    with document.transaction():
        text.clear()
        text.insert(0, title)
    return document.get_update(before)


def replace_content(document: Doc[Any], source: Doc[Any]) -> bytes | None:
    """Make the content and title the same as in `source`. Returns the update that does it.

    Copies instead of going back in time: Yjs never forgets, so others who edit at the same
    moment keep their changes, as with any other edit.
    """
    before = document.get_state()
    content = document.get(CONTENT, type=XmlFragment)
    with document.transaction():
        del content.children[0 : len(content.children)]
        _copy_children(source.get(CONTENT, type=XmlFragment), content)
    update = replace_title(document, read_title(source))
    changed = document.get_update(before)
    return changed if update is not None or changed != EMPTY_UPDATE else None


def _copy_children(source: XmlFragment | XmlElement, target: XmlFragment | XmlElement) -> None:
    for child in source.children:
        if isinstance(child, XmlText):
            text = target.children.append(XmlText())
            for value, marks in child.diff():
                # Positions count bytes, so add at the end instead of counting.
                text.insert(len(text), value, marks or None)
        elif isinstance(child, XmlElement):
            attributes = cast("Iterable[tuple[str, Any]]", child.attributes)
            element = target.children.append(XmlElement(child.tag, dict(attributes)))
            _copy_children(child, element)


def to_prosemirror(document: Doc[Any]) -> dict[str, Any]:
    fragment = document.get(CONTENT, type=XmlFragment)
    return {"type": "doc", "content": list(_convert_children(fragment))}


def from_prosemirror(title: str, content: dict[str, Any]) -> Doc[Any]:
    """A document with this title and content, as the editor would store it."""
    document: Doc[Any] = Doc()
    fragment = document.get(CONTENT, type=XmlFragment)
    text = document.get(TITLE, type=Text)
    with document.transaction():
        _append_nodes(fragment, content.get("content", []))
        text.insert(0, title)
    return document


def _append_nodes(parent: XmlFragment | XmlElement, nodes: Iterable[dict[str, Any]]) -> None:
    text: XmlText | None = None
    for node in nodes:
        if node["type"] == "text":
            if text is None:
                text = parent.children.append(XmlText())
            # Marks without attributes are stored with empty ones, as the editor does.
            marks = {mark["type"]: mark.get("attrs") or {} for mark in node.get("marks", [])}
            text.insert(len(text), node.get("text", ""), marks or None)
            continue
        text = None
        attributes = {
            name: value for name, value in node.get("attrs", {}).items() if value is not None
        }
        element = parent.children.append(XmlElement(node["type"], attributes))
        _append_nodes(element, node.get("content", []))


def find_references(snapshot: dict[str, Any]) -> set[Reference]:
    """IDs come from the browser, so anything that is not a valid one is left out."""
    found: set[Reference] = set()
    pending = [snapshot]
    while pending:
        node = pending.pop()
        pending.extend(node.get("content", ()))
        if node["type"] in _REFERENCES:
            target_type, attribute = _REFERENCES[node["type"]]
            try:
                found.add((target_type, uuid.UUID(node.get("attrs", {}).get(attribute))))
            except ValueError, TypeError, AttributeError:
                continue
    return found


def _convert_children(parent: XmlFragment | XmlElement) -> Iterator[dict[str, Any]]:
    for child in parent.children:
        if isinstance(child, XmlText):
            yield from _convert_text(child)
        elif isinstance(child, XmlElement):
            node: dict[str, Any] = {"type": child.tag}
            # Typed as if it could not be iterated.
            attributes = cast("Iterable[tuple[str, Any]]", child.attributes)
            if attrs := {name: _clean(value) for name, value in attributes}:
                node["attrs"] = attrs
            if content := list(_convert_children(child)):
                node["content"] = content
            yield node


def _convert_text(text: XmlText) -> Iterator[dict[str, Any]]:
    for value, marks in text.diff():
        node = {"type": "text", "text": _clean(value)}
        if marks:
            node["marks"] = [
                # Marks that may overlap, such as comments, are stored as `name--hash`.
                {"type": name.split("--")[0], **({"attrs": _clean(attrs)} if attrs else {})}
                # Yjs keeps no order. The editor puts marks in its own order anyway.
                for name, attrs in sorted(marks.items())
            ]
        yield node


def _clean(value: Any) -> Any:
    """Yjs has no integers, and PostgreSQL's JSON cannot hold the NUL character."""
    match value:
        case str():
            return value.replace("\x00", "")
        case float() if value.is_integer():
            return int(value)
        case dict():
            return {_clean(key): _clean(item) for key, item in value.items()}
        case list():
            return [_clean(item) for item in value]
        case _:
            return value
