import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.core.ordering import key_between


@pytest.mark.parametrize(
    ("before", "after", "expected"),
    [
        (None, None, "a0"),
        ("a0", None, "a1"),
        ("az", None, "b00"),
        ("bzz", None, "c000"),
        (None, "a0", "Zz"),
        (None, "Y00", "Xzzz"),
        (None, "a0V", "a0"),
        (None, "b999", "b99"),
        ("a0", "a1", "a0V"),
        ("a0", "a0V", "a0G"),
        ("a0", "a0G", "a08"),
        ("a0V", "a1", "a0l"),
        ("a0", "a1V", "a1"),
        ("Zz", "a0", "ZzV"),
        ("Zz", "a1", "a0"),
        ("Zz", "a01", "a0"),
        ("b125", "b129", "b127"),
    ],
)
def test_known_keys(before: str | None, after: str | None, expected: str) -> None:
    """The same keys as other implementations of this algorithm produce."""
    assert key_between(before, after) == expected


@given(st.lists(st.integers(min_value=0), max_size=200))
def test_inserting_anywhere_keeps_the_order(places: list[int]) -> None:
    keys: list[str] = []
    for place in places:
        index = place % (len(keys) + 1)
        before = keys[index - 1] if index else None
        after = keys[index] if index < len(keys) else None
        keys.insert(index, key_between(before, after))

    assert keys == sorted(set(keys))


def test_keys_stay_short_when_adding_at_the_end() -> None:
    key = None
    for _ in range(10_000):
        key = key_between(key, None)

    assert key is not None
    assert len(key) <= 4


def test_keys_must_be_in_order() -> None:
    with pytest.raises(ValueError, match="does not sort before"):
        key_between("a1", "a1")
