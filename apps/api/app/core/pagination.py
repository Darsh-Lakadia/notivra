"""Keyset pagination. No OFFSET, so the cost of a page does not depend on how deep it is."""

import base64
import json
from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel, Field, TypeAdapter
from sqlalchemy import Select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from app.core.errors import ValidationFailed

MAX_PAGE_SIZE = 100


class PageParams(BaseModel):
    """Query parameters of a collection endpoint: `Annotated[PageParams, Query()]`."""

    limit: int = Field(default=50, ge=1, le=MAX_PAGE_SIZE)
    cursor: str | None = Field(default=None, max_length=1024)


class CursorPage[T](BaseModel):
    """The response envelope of every collection endpoint."""

    data: list[T]
    next_cursor: str | None = None


def encode_cursor(values: Sequence[Any]) -> str:
    raw = TypeAdapter(list[Any]).dump_json(list(values))
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def decode_cursor(cursor: str, types: Sequence[type[Any]]) -> list[Any]:
    """Cursors come from clients, so each value is validated against its column's type."""
    # binascii.Error, JSONDecodeError and pydantic's ValidationError are all ValueErrors.
    try:
        values = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
        if not isinstance(values, list):
            raise TypeError("a cursor is a list")
        return [
            TypeAdapter(expected).validate_python(value)
            for expected, value in zip(types, values, strict=True)
        ]
    except (TypeError, ValueError) as exc:
        raise ValidationFailed("The pagination cursor is invalid.", code="invalid_cursor") from exc


async def fetch_page[T](
    session: AsyncSession,
    statement: Select[T],
    *,
    keys: Sequence[InstrumentedAttribute[Any]],
    params: PageParams,
    descending: bool = False,
) -> tuple[list[T], str | None]:
    """Return one page of ORM objects and the cursor of the next page.

    `keys` must be NOT NULL columns that identify a row uniquely when taken together.
    """
    if params.cursor is not None:
        after = decode_cursor(params.cursor, [key.type.python_type for key in keys])
        position = tuple_(*keys)
        statement = statement.where(position < after if descending else position > after)

    ordering = [key.desc() if descending else key.asc() for key in keys]
    # One extra row tells whether there is a next page without a COUNT query.
    rows = list(await session.scalars(statement.order_by(*ordering).limit(params.limit + 1)))
    if len(rows) <= params.limit:
        return rows, None
    page = rows[: params.limit]
    return page, encode_cursor([getattr(page[-1], key.key) for key in keys])
