"""What each property type stores, accepts and turns into when its type changes."""

import math
import re
import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from typing import Any

from pydantic import BaseModel, ValidationError

from app.core.errors import ValidationFailed
from app.modules.databases.formula import FormulaType, Result, describe
from app.modules.databases.schemas import (
    DateConfig,
    FormulaConfig,
    NoConfig,
    NumberConfig,
    RelationConfig,
    RollupConfig,
)

MAX_TEXT = 10_000
MAX_URL = 2_000
MAX_EMAIL = 320
MAX_ITEMS = 500
MAX_TITLE = 2000

# Stored in pages.title.
TITLE = "title"
# One row in row_values.
SINGLE = frozenset({"text", "number", "select", "date", "checkbox", "url", "email"})
# Rows in row_value_items.
MULTI = frozenset({"multi_select", "person", "relation"})
COMPUTED = frozenset({"formula", "rollup"})
TEXTUAL = frozenset({"text", "url", "email"})

_CONFIGS: dict[str, type[BaseModel]] = {
    "number": NumberConfig,
    "date": DateConfig,
    "relation": RelationConfig,
    "rollup": RollupConfig,
    "formula": FormulaConfig,
}

# How formulas see the values of a property.
FORMULA_TYPES: dict[str, FormulaType] = {
    "title": FormulaType.TEXT,
    "text": FormulaType.TEXT,
    "url": FormulaType.TEXT,
    "email": FormulaType.TEXT,
    "select": FormulaType.TEXT,
    "number": FormulaType.NUMBER,
    "checkbox": FormulaType.BOOLEAN,
    "date": FormulaType.DATE,
    "multi_select": FormulaType.LIST,
    "person": FormulaType.LIST,
    "relation": FormulaType.LIST,
}

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_URL = re.compile(r"^(https?|mailto|tel):\S+$", re.IGNORECASE)


def validate_config(property_type: str, config: Mapping[str, Any]) -> dict[str, Any]:
    model = _CONFIGS.get(property_type, NoConfig)
    try:
        return model.model_validate(config).model_dump(mode="json")
    except ValidationError as exc:
        message = exc.errors()[0]["msg"]
        raise ValidationFailed(
            f"The settings of this {property_type} property are invalid: {message}",
            code="invalid_config",
        ) from exc


def config_of[M: BaseModel](model: type[M], config: Mapping[str, Any]) -> M:
    return model.model_validate(config)


@dataclass(frozen=True, slots=True)
class Cell:
    """The columns of a row in row_values."""

    text: str | None = None
    number: float | None = None
    date: datetime | None = None
    date_end: datetime | None = None
    has_time: bool | None = None
    flag: bool | None = None
    option_id: uuid.UUID | None = None

    @property
    def is_empty(self) -> bool:
        return self == EMPTY


EMPTY = Cell()


def _invalid(property_type: str, reason: str) -> ValidationFailed:
    return ValidationFailed(
        f"This is not a valid {property_type} value: {reason}", code="invalid_value"
    )


def parse_single(property_type: str, raw: Any, options: Iterable[uuid.UUID]) -> Cell:
    """Check a value from the API. None, "" and false (but for checkboxes) are empty."""
    if raw is None or raw == "":
        return EMPTY
    match property_type:
        case "text" | "url" | "email":
            if not isinstance(raw, str):
                raise _invalid(property_type, "expected a string.")
            value = raw if property_type == "text" else raw.strip()
            if property_type == "text" and len(value) > MAX_TEXT:
                raise _invalid(property_type, f"at most {MAX_TEXT} characters.")
            if property_type == "url" and (len(value) > MAX_URL or not _URL.match(value)):
                raise _invalid(property_type, "a web address starts with https://.")
            if property_type == "email" and (len(value) > MAX_EMAIL or not _EMAIL.match(value)):
                raise _invalid(property_type, "expected an email address.")
            return Cell(text=value) if value else EMPTY
        case "number":
            if isinstance(raw, bool) or not isinstance(raw, int | float) or not math.isfinite(raw):
                raise _invalid(property_type, "expected a number.")
            return Cell(number=float(raw))
        case "checkbox":
            if not isinstance(raw, bool):
                raise _invalid(property_type, "expected true or false.")
            return Cell(flag=True) if raw else EMPTY
        case "select":
            option = _uuid(property_type, raw)
            if option not in set(options):
                raise _invalid(property_type, "this option does not exist.")
            return Cell(option_id=option)
        case "date":
            return _parse_date(raw)
    raise ValidationFailed(f"{property_type} values cannot be set.", code="read_only")


def _parse_date(raw: Any) -> Cell:
    if not isinstance(raw, dict) or not isinstance(raw.get("start"), str):
        raise _invalid("date", 'expected {"start": "2026-01-31"}.')
    has_time = bool(raw.get("has_time", False))
    start = _moment(raw["start"], has_time=has_time)
    end = None
    if raw.get("end"):
        if not isinstance(raw["end"], str):
            raise _invalid("date", "the end must be a date.")
        end = _moment(raw["end"], has_time=has_time)
        if end < start:
            raise _invalid("date", "the end is before the start.")
    return Cell(date=start, date_end=end, has_time=has_time)


def _moment(raw: str, *, has_time: bool) -> datetime:
    try:
        if not has_time:
            return datetime.combine(date.fromisoformat(raw[:10]), time(), UTC)
        parsed = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise _invalid("date", f"{raw!r} is not an ISO 8601 date.") from exc
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)


def parse_items(property_type: str, raw: Any, options: Iterable[uuid.UUID]) -> list[uuid.UUID]:
    """Options, people or rows. Whether people and rows exist is checked by the caller."""
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise _invalid(property_type, "expected a list of IDs.")
    items = list(dict.fromkeys(_uuid(property_type, item) for item in raw))
    if len(items) > MAX_ITEMS:
        raise _invalid(property_type, f"at most {MAX_ITEMS} items.")
    if property_type == "multi_select" and not set(items) <= set(options):
        raise _invalid(property_type, "an option does not exist.")
    return items


def parse_title(raw: Any) -> str:
    if raw is None:
        return ""
    if not isinstance(raw, str) or len(raw) > MAX_TITLE:
        raise _invalid("title", f"expected a string of at most {MAX_TITLE} characters.")
    return raw


def _uuid(property_type: str, raw: Any) -> uuid.UUID:
    try:
        return uuid.UUID(str(raw))
    except ValueError as exc:
        raise _invalid(property_type, f"{raw!r} is not an ID.") from exc


# --- Out to the API ---


def cell_to_json(property_type: str, cell: Cell, result_type: str | None = None) -> Any:
    kind = result_type if property_type in COMPUTED else property_type
    match kind:
        case "text" | "url" | "email":
            return cell.text
        case "number":
            return cell.number
        case "checkbox" | "boolean":
            return cell.flag if property_type in COMPUTED else bool(cell.flag)
        case "select":
            return str(cell.option_id) if cell.option_id else None
        case "date":
            if cell.date is None:
                return None
            return {
                "start": _moment_json(cell.date, has_time=bool(cell.has_time)),
                "end": _moment_json(cell.date_end, has_time=bool(cell.has_time))
                if cell.date_end
                else None,
                "has_time": bool(cell.has_time),
            }
    return None


def _moment_json(value: datetime, *, has_time: bool) -> str:
    if not has_time:
        return value.date().isoformat()
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


# --- Computed values ---


def result_to_cell(result_type: str, result: Result) -> Cell:
    """A formula or rollup result, stored so that it can be filtered and sorted."""
    if result is None:
        return EMPTY
    match result_type:
        case "number":
            assert isinstance(result, float | int)  # noqa: S101
            return Cell(number=float(result))
        case "boolean":
            return Cell(flag=bool(result))
        case "date":
            assert isinstance(result, datetime)  # noqa: S101
            has_time = (result.hour, result.minute, result.second) != (0, 0, 0)
            return Cell(date=result, has_time=has_time)
    text = describe(result)
    return Cell(text=text[:MAX_TEXT]) if text else EMPTY


def cell_to_result(property_type: str, cell: Cell, result_type: str | None = None) -> Result:
    """A stored single value, as formulas and rollups see it. Select options need their name,
    which the caller passes in `text`."""
    kind = result_type if property_type in COMPUTED else property_type
    match kind:
        case "number":
            return cell.number
        case "checkbox":
            return bool(cell.flag)
        case "boolean":
            return cell.flag
        case "date":
            return cell.date
    return cell.text


def formula_type_of(result_type: str) -> FormulaType:
    return FormulaType(result_type)


def result_type_of(formula_type: FormulaType) -> str:
    """Lists are stored as text."""
    return "text" if formula_type == FormulaType.LIST else formula_type.value


# --- Changing the type of a property ---

_TRUE = {"true", "yes", "1", "checked", "x", "✓"}


def convert(result: Result, to_type: str) -> Cell | list[str] | None:
    """A value as the new type sees it. Lists of names come back for select and multi-select,
    which the caller turns into options. None: the value is dropped."""
    if result is None or result in ("", ()):
        return None
    match to_type:
        case "text" | "url" | "email":
            text = describe(result)[:MAX_TEXT]
            if to_type == "url" and not _URL.match(text):
                return None
            if to_type == "email" and not _EMAIL.match(text):
                return None
            return Cell(text=text)
        case "number":
            number = _to_number(result)
            return None if number is None else Cell(number=number)
        case "checkbox":
            if isinstance(result, bool):
                return Cell(flag=True) if result else None
            if isinstance(result, float | int):
                return Cell(flag=True) if result != 0 else None
            if isinstance(result, tuple):
                return Cell(flag=True)
            return Cell(flag=True) if str(result).strip().lower() in _TRUE else None
        case "date":
            if isinstance(result, datetime):
                return Cell(date=result, has_time=(result.hour, result.minute) != (0, 0))
            if isinstance(result, str):
                try:
                    return _parse_date({"start": result.strip(), "has_time": len(result) > 10})
                except ValidationFailed:
                    return None
            return None
        case "select" | "multi_select":
            names = (
                list(result)
                if isinstance(result, tuple)
                else [part.strip() for part in describe(result).split(",")]
            )
            names = [name[:100] for name in names if name]
            return names[:1] if to_type == "select" else names
    return None


def _to_number(result: Result) -> float | None:
    if isinstance(result, bool):
        return 1.0 if result else 0.0
    if isinstance(result, float | int):
        return float(result)
    if isinstance(result, str):
        try:
            number = float(result.strip().replace(",", ""))
        except ValueError:
            return None
        return number if math.isfinite(number) else None
    return None
