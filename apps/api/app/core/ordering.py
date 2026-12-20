"""Fractional indexing: text keys between any two others, so that moving an item writes one row.

This is the widely used algorithm by David Greenspan (https://observablehq.com/@dgreensp/
implementing-fractional-indexing). A key is an integer part, whose first character gives its
length, and an optional fraction. Adding at either end only counts the integer up or down, so keys
stay short. Keys must be compared byte by byte: `COLLATE "C"` in PostgreSQL.
"""

_DIGITS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
_FIRST = "a0"


def key_between(before: str | None, after: str | None) -> str:
    """Return a key that sorts after `before` and before `after`. None means no limit."""
    if before is not None and after is not None and before >= after:
        raise ValueError(f"{before!r} does not sort before {after!r}")
    if before is None:
        if after is None:
            return _FIRST
        integer, fraction = _split(after)
        if fraction:
            return integer
        lower = _step(integer, -1)
        if lower is None:
            raise OverflowError("There is no key before the smallest one")
        return lower
    integer, fraction = _split(before)
    if after is None:
        higher = _step(integer, 1)
        return higher if higher is not None else integer + _midpoint(fraction, None)
    after_integer, after_fraction = _split(after)
    if integer == after_integer:
        return integer + _midpoint(fraction, after_fraction)
    higher = _step(integer, 1)
    if higher is not None and higher < after:
        return higher
    return integer + _midpoint(fraction, None)


def _split(key: str) -> tuple[str, str]:
    head = key[0]
    length = ord(head) - ord("a") + 2 if head >= "a" else ord("Z") - ord(head) + 2
    return key[:length], key[length:]


def _step(integer: str, by: int) -> str | None:
    """Count up or down by one. None at the end of the range."""
    head, digits = integer[0], list(integer[1:])
    overflow, reset = (_DIGITS[-1], _DIGITS[0]) if by > 0 else (_DIGITS[0], _DIGITS[-1])
    for index in reversed(range(len(digits))):
        if digits[index] != overflow:
            digits[index] = _DIGITS[_DIGITS.index(digits[index]) + by]
            return head + "".join(digits)
        digits[index] = reset
    # Every digit overflowed, so the length changes. "Z" is followed by "a".
    if head == ("z" if by > 0 else "A"):
        return None
    if by > 0:
        head = "a" if head == "Z" else chr(ord(head) + 1)
    else:
        head = "Z" if head == "a" else chr(ord(head) - 1)
    length = ord(head) - ord("a") + 1 if head >= "a" else ord("Z") - ord(head) + 1
    return head + reset * length


def _midpoint(before: str, after: str | None) -> str:
    """A fraction between two others. Fractions never end in the digit zero."""
    if after is not None:
        # Skip what both have in common. A missing digit counts as zero.
        shared = 0
        while shared < len(after) and (before[shared : shared + 1] or "0") == after[shared]:
            shared += 1
        if shared:
            return after[:shared] + _midpoint(before[shared:], after[shared:])
    low = _DIGITS.index(before[0]) if before else 0
    high = _DIGITS.index(after[0]) if after else len(_DIGITS)
    if high - low > 1:
        return _DIGITS[(low + high + 1) // 2]
    if after and len(after) > 1:
        return after[0]
    return _DIGITS[low] + _midpoint(before[1:], None)
