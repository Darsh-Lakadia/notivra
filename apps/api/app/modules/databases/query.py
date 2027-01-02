"""Filters, sorts, search and groups as SQL (DB-04, DB-05).

Every condition is a correlated EXISTS on row_values or row_value_items, which the partial
indexes per value type serve. Conditions on properties that no longer exist are left out, so
that a saved view keeps working when a property is deleted.
"""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from sqlalchemy import (
    Boolean,
    ColumnElement,
    DateTime,
    Integer,
    Select,
    Text,
    Uuid,
    and_,
    column,
    exists,
    false,
    func,
    not_,
    or_,
    select,
    table,
    true,
)

from app.core.errors import ValidationFailed
from app.core.pagination import decode_cursor, encode_cursor
from app.modules.databases.models import Item, Option, Value
from app.modules.databases.schemas import Condition, FilterGroup, GroupFilter, Sort
from app.modules.databases.types import COMPUTED, MULTI, TEXTUAL

# The pages table, with the columns that rows need. This module does not know the pages module.
pages = table(
    "pages",
    column("id", Uuid),
    column("parent_id", Uuid),
    column("workspace_id", Uuid),
    column("kind", Text),
    column("title", Text),
    column("icon", Text),
    column("icon_file_id", Uuid),
    column("cover_preset", Text),
    column("cover_file_id", Uuid),
    column("cover_position", Integer),
    column("position", Text(collation="C")),
    column("created_at", DateTime(timezone=True)),
    column("updated_at", DateTime(timezone=True)),
    column("deleted_at", DateTime(timezone=True)),
    column("archived_at", DateTime(timezone=True)),
)


@dataclass(frozen=True, slots=True)
class PropertyInfo:
    id: uuid.UUID
    type: str
    # For formulas and rollups.
    result_type: str | None = None


def rows_of(workspace_id: uuid.UUID, database_id: uuid.UUID) -> ColumnElement[bool]:
    # With the workspace, the index of children gives the rows in their order, so a page of
    # results reads only its rows instead of all of them.
    return and_(
        pages.c.workspace_id == workspace_id,
        pages.c.parent_id == database_id,
        pages.c.kind == "row",
        pages.c.deleted_at.is_(None),
        pages.c.archived_at.is_(None),
    )


def _kind(info: PropertyInfo) -> str:
    """How the values of a property are stored and compared."""
    if info.type in COMPUTED:
        return {"number": "number", "boolean": "bool", "date": "date"}.get(
            info.result_type or "", "text"
        )
    if info.type in TEXTUAL:
        return "text"
    if info.type in MULTI:
        return "items"
    return {"checkbox": "bool", "select": "option"}.get(info.type, info.type)


_COLUMNS: dict[str, Any] = {
    "text": Value.value_text,
    "number": Value.value_number,
    "bool": Value.value_bool,
    "date": Value.value_date,
    "option": Value.value_option_id,
}


def _invalid(message: str) -> ValidationFailed:
    return ValidationFailed(message, code="invalid_filter")


# --- Filters ---


def compile_filter(
    group: FilterGroup, properties: Mapping[uuid.UUID, PropertyInfo]
) -> ColumnElement[bool]:
    parts = []
    for item in group.conditions:
        if isinstance(item, FilterGroup):
            parts.append(compile_filter(item, properties))
        elif (info := properties.get(item.property_id)) is not None:
            parts.append(_condition(item, info))
    if not parts:
        return true()
    return and_(*parts) if group.combinator == "and" else or_(*parts)


def _condition(condition: Condition, info: PropertyInfo) -> ColumnElement[bool]:
    op, value, kind = condition.operator, condition.value, _kind(info)
    if info.type == "title":
        title = pages.c.title
        if op == "is_empty":
            return title == ""
        if op == "is_not_empty":
            return title != ""
        return _text_match(title, op, _text_value(value))
    if kind == "items":
        return _items(info.id, op, value)

    column_ = _COLUMNS[kind]

    def has(condition_: ColumnElement[bool]) -> ColumnElement[bool]:
        return exists().where(Value.row_id == pages.c.id, Value.property_id == info.id, condition_)

    if op == "is_empty":
        return not_(has(column_.is_not(None)))
    if op == "is_not_empty":
        return has(column_.is_not(None))
    if kind == "text":
        text = _text_value(value)
        if op in ("not_equals", "not_contains"):
            positive = "equals" if op == "not_equals" else "contains"
            return not_(has(_text_match(column_, positive, text)))
        return has(_text_match(column_, op, text))
    if kind == "number":
        number = _number_value(value)
        comparisons = {
            "equals": column_ == number,
            "greater_than": column_ > number,
            "greater_than_or_equal": column_ >= number,
            "less_than": column_ < number,
            "less_than_or_equal": column_ <= number,
        }
        if op == "not_equals":
            return not_(has(column_ == number))
        if op not in comparisons:
            raise _invalid(f"Numbers cannot be filtered with {op}.")
        return has(comparisons[op])
    if kind == "bool":
        if op != "equals" or not isinstance(value, bool):
            raise _invalid("Checkboxes are filtered with equals true or false.")
        checked = has(column_.is_(True))
        return checked if value else not_(checked)
    if kind == "option":
        option = _id_value(value)
        if op == "equals":
            return has(column_ == option)
        if op == "not_equals":
            return not_(has(column_ == option))
        raise _invalid(f"Select properties cannot be filtered with {op}.")
    start, end = _day_value(value)
    dates = {
        "equals": and_(column_ >= start, column_ < end),
        "before": column_ < start,
        "after": column_ >= end,
        "on_or_before": column_ < end,
        "on_or_after": column_ >= start,
    }
    if op == "not_equals":
        return not_(has(dates["equals"]))
    if op not in dates:
        raise _invalid(f"Dates cannot be filtered with {op}.")
    return has(dates[op])


def _text_match(column_: ColumnElement[Any], op: str, text: str) -> ColumnElement[bool]:
    match op:
        case "equals":
            return func.lower(column_) == text.lower()
        case "not_equals":
            return func.lower(column_) != text.lower()
        case "contains":
            return column_.icontains(text, autoescape=True)
        case "not_contains":
            return not_(column_.icontains(text, autoescape=True))
        case "starts_with":
            return column_.istartswith(text, autoescape=True)
        case "ends_with":
            return column_.iendswith(text, autoescape=True)
    raise _invalid(f"Text cannot be filtered with {op}.")


def _items(property_id: uuid.UUID, op: str, value: Any) -> ColumnElement[bool]:
    def has(*conditions: ColumnElement[bool]) -> ColumnElement[bool]:
        return exists().where(
            Item.row_id == pages.c.id, Item.property_id == property_id, *conditions
        )

    match op:
        case "is_empty":
            return not_(has())
        case "is_not_empty":
            return has()
        case "contains" | "equals":
            return has(Item.item_id == _id_value(value))
        case "not_contains" | "not_equals":
            return not_(has(Item.item_id == _id_value(value)))
    raise _invalid(f"Lists cannot be filtered with {op}.")


def _text_value(value: Any) -> str:
    if not isinstance(value, str) or len(value) > 1000:
        raise _invalid("This filter needs a text.")
    return value


def _number_value(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise _invalid("This filter needs a number.")
    return float(value)


def _id_value(value: Any) -> uuid.UUID:
    try:
        return uuid.UUID(str(value))
    except ValueError as exc:
        raise _invalid("This filter needs an option, a person or a row.") from exc


def _day_value(value: Any) -> tuple[datetime, datetime]:
    """A day, from its start to the start of the next. Days are in UTC, as stored dates are.
    For a date with a time, its day counts."""
    if not isinstance(value, str):
        raise _invalid("This filter needs a date such as 2026-01-31.")
    try:
        start = datetime.combine(date.fromisoformat(value[:10]), time(), UTC)
    except ValueError as exc:
        raise _invalid(f"{value!r} is not an ISO 8601 date.") from exc
    return start, start + timedelta(days=1)


def search(text: str | None) -> ColumnElement[bool]:
    """The title, or any text value, contains it."""
    if not text or not text.strip():
        return true()
    text = text.strip()
    return or_(
        pages.c.title.icontains(text, autoescape=True),
        exists().where(
            Value.row_id == pages.c.id, Value.value_text.icontains(text, autoescape=True)
        ),
    )


def in_group(group: GroupFilter, info: PropertyInfo) -> ColumnElement[bool]:
    """The rows of one board column."""
    kind = _kind(info)
    if kind == "items":
        if group.value is None:
            return _items(info.id, "is_empty", None)
        return _items(info.id, "contains", group.value)
    if kind == "bool":
        return _condition(
            Condition(property_id=info.id, operator="equals", value=bool(group.value)), info
        )
    if kind == "option":
        if group.value is None:
            return _condition(Condition(property_id=info.id, operator="is_empty"), info)
        return _condition(
            Condition(property_id=info.id, operator="equals", value=group.value), info
        )
    raise ValidationFailed(
        "Rows can be grouped by select, multi-select, person or checkbox properties.",
        code="invalid_group",
    )


def can_group(info: PropertyInfo) -> bool:
    return info.type in ("select", "multi_select", "person", "checkbox")


# --- Sorting with keyset pagination ---


@dataclass(frozen=True, slots=True)
class SortKey:
    expression: ColumnElement[Any]
    descending: bool
    type: type


def sort_keys(sorts: Sequence[Sort], properties: Mapping[uuid.UUID, PropertyInfo]) -> list[SortKey]:
    """The sorts that can be applied, then the manual order and the ID."""
    keys: list[SortKey] = []
    for item in sorts:
        info = properties.get(item.property_id)
        if info is None:
            continue
        descending = item.direction == "descending"
        expression, kind_type = _sort_expression(info)
        if expression is not None:
            keys.append(SortKey(expression, descending, kind_type))
    keys.append(SortKey(pages.c.position, descending=False, type=str))
    keys.append(SortKey(pages.c.id, descending=False, type=uuid.UUID))
    return keys


def _sort_expression(info: PropertyInfo) -> tuple[ColumnElement[Any] | None, type]:
    if info.type == "title":
        return func.lower(pages.c.title), str
    kind = _kind(info)
    if kind == "items":
        return None, str

    def value_of(expression: Any) -> ColumnElement[Any]:
        return (
            select(expression)
            .where(Value.row_id == pages.c.id, Value.property_id == info.id)
            .scalar_subquery()
        )

    if kind == "option":
        position = (
            select(Option.position)
            .join(Value, Value.value_option_id == Option.id)
            .where(Value.row_id == pages.c.id, Value.property_id == info.id)
            .scalar_subquery()
        )
        return position, str
    if kind == "text":
        return value_of(func.lower(Value.value_text)), str
    if kind == "bool":
        # Unchecked boxes are stored as no value.
        return func.coalesce(value_of(Value.value_bool), false()).cast(Boolean), bool
    return value_of(_COLUMNS[kind]), {"number": float, "date": datetime}[kind]


def order_by(keys: Sequence[SortKey]) -> list[ColumnElement[Any]]:
    return [
        (key.expression.desc() if key.descending else key.expression.asc()).nulls_last()
        for key in keys
    ]


def after(keys: Sequence[SortKey], cursor: str) -> ColumnElement[bool]:
    """Rows that come after the cursor in this order. Empty values come last either way."""
    values = decode_cursor(cursor, [key.type | None for key in keys])  # type: ignore[misc]

    def build(index: int) -> ColumnElement[bool]:
        if index == len(keys):
            return false()
        key, value = keys[index], values[index]
        if value is None:
            return and_(key.expression.is_(None), build(index + 1))
        beyond = key.expression < value if key.descending else key.expression > value
        return or_(
            beyond, key.expression.is_(None), and_(key.expression == value, build(index + 1))
        )

    return build(0)


def cursor_after(keys: Sequence[SortKey], row: Mapping[str, Any]) -> str:
    return encode_cursor([row[f"sort_{index}"] for index in range(len(keys))])


def with_sort_values(statement: Select[Any], keys: Sequence[SortKey]) -> Select[Any]:
    """The values of the sort keys come with each row, for the next cursor."""
    return statement.add_columns(
        *(key.expression.label(f"sort_{index}") for index, key in enumerate(keys))
    )
