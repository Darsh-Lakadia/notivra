import base64
import datetime as dt
import uuid

import pytest

from app.core.errors import ValidationFailed
from app.core.pagination import decode_cursor, encode_cursor


def test_cursor_round_trip_restores_types() -> None:
    values = [dt.datetime(2026, 12, 18, 9, 30, 0, 123456, tzinfo=dt.UTC), uuid.uuid7(), "é", 7]

    decoded = decode_cursor(encode_cursor(values), [dt.datetime, uuid.UUID, str, int])

    assert decoded == values


@pytest.mark.parametrize(
    "cursor",
    [
        "not base64!",
        "é",
        base64.urlsafe_b64encode(b"not json").decode(),
        base64.urlsafe_b64encode(b'{"a": 1}').decode(),
        base64.urlsafe_b64encode(b"5").decode(),
        encode_cursor([]),
        encode_cursor(["not-a-uuid"]),
        encode_cursor([uuid.uuid7(), "extra"]),
    ],
)
def test_tampered_cursor_is_a_validation_error(cursor: str) -> None:
    with pytest.raises(ValidationFailed) as caught:
        decode_cursor(cursor, [uuid.UUID])

    assert caught.value.code == "invalid_cursor"
