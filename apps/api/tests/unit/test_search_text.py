from app.modules.search.text import MAX_WORDS, blocks_of, chunks_of


def test_blocks_keep_the_words_of_each_block() -> None:
    snapshot = {
        "type": "doc",
        "content": [
            {"type": "heading", "content": [{"type": "text", "text": "Plan"}]},
            {
                "type": "paragraph",
                "content": [
                    {"type": "text", "text": "Ask "},
                    {"type": "mention", "attrs": {"id": "x", "label": "Ada"}},
                    {"type": "text", "text": " about it"},
                ],
            },
            {"type": "image", "attrs": {"fileId": "y", "caption": "The beach"}},
            {"type": "file", "attrs": {"fileId": "z", "name": "budget.pdf"}},
            {
                "type": "bulletList",
                "content": [
                    {
                        "type": "listItem",
                        "content": [
                            {"type": "paragraph", "content": [{"type": "text", "text": "One"}]}
                        ],
                    }
                ],
            },
            {"type": "paragraph"},
        ],
    }

    assert blocks_of(snapshot) == ["Plan", "Ask  Ada  about it", "The beach", "budget.pdf", "One"]


def test_chunks_have_about_the_same_number_of_words() -> None:
    blocks = ["word " * 700] * 10

    chunks = chunks_of(blocks, size=2000)

    assert [len(chunk.split()) for chunk in chunks] == [2000, 2000, 2000, 1000]


def test_a_block_longer_than_a_chunk_is_split() -> None:
    assert [len(chunk.split()) for chunk in chunks_of(["a " * 4500], size=2000)] == [
        2000,
        2000,
        500,
    ]


def test_very_long_pages_are_cut() -> None:
    chunks = chunks_of(["a " * (MAX_WORDS + 5000)])

    assert sum(len(chunk.split()) for chunk in chunks) == MAX_WORDS
