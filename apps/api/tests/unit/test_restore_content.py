from typing import Any

from pycrdt import Doc, Text, XmlElement, XmlFragment, XmlText

from app.modules.documents.content import (
    CONTENT,
    TITLE,
    load_document,
    replace_content,
    to_prosemirror,
)


def page(title: str, *lines: tuple[str, dict[str, Any] | None]) -> Doc[Any]:
    document: Doc[Any] = Doc()
    document.get(TITLE, type=Text).insert(0, title)
    content = document.get(CONTENT, type=XmlFragment)
    for line, marks in lines:
        paragraph = content.children.append(XmlElement("paragraph", {"align": "left"}))
        paragraph.children.append(XmlText()).insert(0, line, marks)
    content.children.append(XmlElement("image", {"fileId": "f1", "width": "50"}))
    return document


def test_brings_back_content_title_and_formatting() -> None:
    old = page("Plan 😀", ("Old idea", {"bold": {}}), ("Café", None))
    current = page("Plan v2", ("New idea", None))
    other = load_document(current.get_update())

    update = replace_content(current, old)

    assert update is not None
    assert to_prosemirror(current) == to_prosemirror(old)
    # Others get the same result from the update alone.
    other.apply_update(update)
    assert to_prosemirror(other) == to_prosemirror(old)
    assert str(other.get(TITLE, type=Text)) == "Plan 😀"


def test_keeps_edits_that_others_make_at_the_same_time() -> None:
    old = page("Plan", ("Old", None))
    current = page("Plan", ("Now", None))
    other = load_document(current.get_update())
    other.get(CONTENT, type=XmlFragment).children.append(XmlElement("paragraph"))

    update = replace_content(current, old)
    assert update is not None
    other.apply_update(update)
    current.apply_update(other.get_update(current.get_state()))

    assert to_prosemirror(current) == to_prosemirror(other)
    assert len(to_prosemirror(current)["content"]) == 3
