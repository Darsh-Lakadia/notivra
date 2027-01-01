import uuid

import pytest

from app.modules.comments.content import MAX_TEXT, InvalidComment, clean_body

ADA = "01a28dd5-c262-7634-b59b-7adf84468eb0"


def doc(*content: dict[str, object]) -> dict[str, object]:
    return {"type": "doc", "content": [{"type": "paragraph", "content": list(content)}]}


def test_keeps_text_marks_breaks_and_mentions() -> None:
    body = doc(
        {"type": "text", "text": "Hi ", "marks": [{"type": "italic"}]},
        {"type": "mention", "attrs": {"id": ADA, "label": "Ada", "extra": 1}},
        {"type": "hardBreak"},
        {
            "type": "text",
            "text": "see",
            "marks": [{"type": "link", "attrs": {"href": "https://x.org"}}],
        },
    )

    cleaned = clean_body(body)

    assert cleaned.text == "Hi @Ada\nsee"
    assert cleaned.mentions == [uuid.UUID(ADA)]
    assert cleaned.body["content"][0]["content"][1] == {
        "type": "mention",
        "attrs": {"id": ADA, "label": "Ada"},
    }


def test_drops_what_comments_cannot_have() -> None:
    cleaned = clean_body(
        doc(
            {"type": "text", "text": "a", "marks": [{"type": "link", "attrs": {"href": "data:x"}}]},
            {"type": "mention", "attrs": {"id": "not-an-id"}},
            {"type": "image"},
            {"type": "text", "text": ""},
        )
    )

    assert cleaned.body == doc({"type": "text", "text": "a"})


@pytest.mark.parametrize(
    "body",
    [None, [], {"type": "paragraph"}, doc(), doc({"type": "text", "text": " \n "})],
)
def test_refuses_empty_or_foreign_bodies(body: object) -> None:
    with pytest.raises(InvalidComment):
        clean_body(body)


def test_refuses_very_long_comments() -> None:
    with pytest.raises(InvalidComment):
        clean_body(doc({"type": "text", "text": "x" * (MAX_TEXT + 1)}))
