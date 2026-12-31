import uuid
from typing import Any

from pycrdt import Doc, XmlElement, XmlFragment, XmlText

from app.modules.documents.content import (
    EMPTY_UPDATE,
    find_references,
    load_document,
    new_state,
    read_title,
    replace_title,
    to_prosemirror,
)


def test_converts_nodes_attributes_and_marks() -> None:
    document: Doc[Any] = Doc()
    content = document.get("default", type=XmlFragment)
    heading, text = XmlElement("heading"), XmlText()
    content.children.append(heading)
    heading.attributes["level"] = 2
    heading.attributes["id"] = None
    heading.children.append(text)
    text.insert(0, "Hello ")
    text.insert(6, "wor\x00ld", {"bold": {}, "comment--a1B2": {"id": "c1"}})
    heading.children.append(XmlElement("hardBreak"))
    content.children.append(XmlElement("horizontalRule"))

    assert to_prosemirror(load_document(document.get_update())) == {
        "type": "doc",
        "content": [
            {
                "type": "heading",
                "attrs": {"level": 2, "id": None},
                "content": [
                    {"type": "text", "text": "Hello "},
                    {
                        "type": "text",
                        "text": "world",
                        "marks": [{"type": "bold"}, {"type": "comment", "attrs": {"id": "c1"}}],
                    },
                    {"type": "hardBreak"},
                ],
            },
            {"type": "horizontalRule"},
        ],
    }


def test_finds_references_at_any_depth() -> None:
    user, page, file = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    mention = {"type": "mention", "attrs": {"id": str(user)}}
    snapshot = {
        "type": "doc",
        "content": [
            {"type": "paragraph", "content": [mention, mention, {"type": "text", "text": "x"}]},
            {"type": "bulletList", "content": [{"type": "pageLink", "attrs": {"id": str(page)}}]},
            {"type": "image", "attrs": {"fileId": str(file)}},
            # Content comes from a browser and can say anything.
            {"type": "mention"},
            {"type": "pageMention", "attrs": {"id": "nonsense"}},
            {"type": "file", "attrs": {"fileId": 5}},
        ],
    }
    assert find_references(snapshot) == {("user", user), ("page", page), ("file", file)}


def test_titles() -> None:
    assert new_state("") == EMPTY_UPDATE
    document = load_document(new_state("Plan"))
    assert read_title(document) == "Plan"
    assert replace_title(document, "Plan") is None
    update = replace_title(document, "Two\nlines\x00")
    assert update is not None
    assert read_title(load_document(new_state(""), [document.get_update()])) == "Two lines"
