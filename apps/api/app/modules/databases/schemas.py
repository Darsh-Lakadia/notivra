"""The shapes of databases in the API. Values travel as JSON, by property type:

| Type | Value |
|---|---|
| title, text, url, email | a string |
| number | a number |
| select | an option ID |
| multi_select, person, relation | a list of option, user or row IDs |
| date | `{"start": ISO date or date-time, "end": … or null, "has_time": bool}` |
| checkbox | a boolean |
| formula, rollup | by `result_type`: a number, string, boolean or date as above |

An empty value is `null`, or `[]` for lists.
"""

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.modules.databases.models import MAX_OPTION_NAME, MAX_PROPERTY_NAME, MAX_VIEW_NAME

PropertyType = Literal[
    "title",
    "text",
    "number",
    "select",
    "multi_select",
    "date",
    "checkbox",
    "url",
    "email",
    "person",
    "relation",
    "rollup",
    "formula",
]
# The types of computed values.
ResultType = Literal["number", "text", "boolean", "date"]
ViewType = Literal["table", "board", "list", "gallery", "calendar"]
Color = Literal[
    "default", "gray", "brown", "orange", "yellow", "green", "blue", "purple", "pink", "red"
]

PropertyName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_PROPERTY_NAME)
]
OptionName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_OPTION_NAME)
]
ViewName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_VIEW_NAME)
]

MAX_PROPERTIES = 200
MAX_OPTIONS = 500
MAX_VIEWS = 50
MAX_CONDITIONS = 50
MAX_FILTER_DEPTH = 3
MAX_SORTS = 10

# --- Property configuration, by type ---

NumberFormat = Literal[
    "number", "number_with_commas", "percent", "dollar", "euro", "pound", "yen", "rupee"
]
RollupFunction = Literal[
    "show_original",
    "count_all",
    "count_values",
    "count_unique",
    "count_empty",
    "count_not_empty",
    "percent_empty",
    "percent_not_empty",
    "sum",
    "average",
    "median",
    "min",
    "max",
    "range",
    "earliest_date",
    "latest_date",
    "date_range",
    "checked",
    "unchecked",
    "percent_checked",
    "percent_unchecked",
]


class NoConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NumberConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format: NumberFormat = "number"
    # None: as many as the number has.
    decimals: int | None = Field(default=None, ge=0, le=8)


class DateConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format: Literal["relative", "short", "long", "iso"] = "long"


class RelationConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    database_id: uuid.UUID
    # The property on the other side of a two-way relation. The server sets it.
    paired_property_id: uuid.UUID | None = None


class RollupConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    relation_property_id: uuid.UUID
    # A property of the related database.
    target_property_id: uuid.UUID
    function: RollupFunction = "show_original"


class FormulaConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expression: str = Field(max_length=2000)


class OptionInput(BaseModel):
    # None: a new option.
    id: uuid.UUID | None = None
    name: OptionName
    color: Color = "default"


class OptionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    color: Color


class CreatePropertyRequest(BaseModel):
    name: PropertyName
    type: PropertyType
    config: dict[str, Any] = Field(default_factory=dict)
    options: list[OptionInput] = Field(default_factory=list, max_length=MAX_OPTIONS)
    # For relations: also add a property to the other database, with this name.
    paired_name: PropertyName | None = None
    # None: at the end.
    after_id: uuid.UUID | None = None


class UpdatePropertyRequest(BaseModel):
    """Only the fields that are given change. `options` replaces all options."""

    name: PropertyName | None = None
    type: PropertyType | None = None
    config: dict[str, Any] | None = None
    options: list[OptionInput] | None = Field(default=None, max_length=MAX_OPTIONS)
    # The property it comes after. Give the property's own ID to move it to the start.
    after_id: uuid.UUID | None = None


class PropertyResponse(BaseModel):
    id: uuid.UUID
    name: str
    type: PropertyType
    config: dict[str, Any]
    options: list[OptionResponse]
    # For formulas and rollups: the type of their values. None while the formula is invalid.
    result_type: ResultType | None
    # Why a formula or rollup cannot be computed.
    problem: str | None


# --- Filters and sorts ---

Operator = Literal[
    "equals",
    "not_equals",
    "contains",
    "not_contains",
    "starts_with",
    "ends_with",
    "greater_than",
    "greater_than_or_equal",
    "less_than",
    "less_than_or_equal",
    "before",
    "after",
    "on_or_before",
    "on_or_after",
    "is_empty",
    "is_not_empty",
]


class Condition(BaseModel):
    property_id: uuid.UUID
    operator: Operator
    # Of the property's type. Not needed for is_empty and is_not_empty.
    value: Any = None


class FilterGroup(BaseModel):
    combinator: Literal["and", "or"] = "and"
    conditions: list[Condition | FilterGroup] = Field(max_length=MAX_CONDITIONS)

    @model_validator(mode="after")
    def _limits(self) -> Self:
        if _depth(self) > MAX_FILTER_DEPTH:
            raise ValueError(f"Filters can be nested {MAX_FILTER_DEPTH} levels deep.")
        if _count(self) > MAX_CONDITIONS:
            raise ValueError(f"A filter can have at most {MAX_CONDITIONS} conditions.")
        return self


def _depth(group: FilterGroup) -> int:
    inner = [_depth(item) for item in group.conditions if isinstance(item, FilterGroup)]
    return 1 + max(inner, default=0)


def _count(group: FilterGroup) -> int:
    return sum(_count(item) if isinstance(item, FilterGroup) else 1 for item in group.conditions)


class Sort(BaseModel):
    property_id: uuid.UUID
    direction: Literal["ascending", "descending"] = "ascending"


# --- Views ---


class ViewProperty(BaseModel):
    id: uuid.UUID
    visible: bool = True
    # Table column width in pixels.
    width: int | None = Field(default=None, ge=60, le=1200)


class ViewConfig(BaseModel):
    filter: FilterGroup | None = None
    sorts: list[Sort] = Field(default_factory=list, max_length=MAX_SORTS)
    # Board columns, or groups in other views.
    group_by: uuid.UUID | None = None
    # The order, visibility and width of properties. Properties left out come at the end.
    properties: list[ViewProperty] = Field(default_factory=list, max_length=MAX_PROPERTIES)
    # The date property that places rows in a calendar.
    date_property_id: uuid.UUID | None = None
    card_size: Literal["small", "medium", "large"] = "medium"
    # Gallery cards show the row's cover.
    show_cover: bool = True
    wrap_cells: bool = False


class CreateViewRequest(BaseModel):
    name: ViewName
    type: ViewType
    config: ViewConfig = Field(default_factory=ViewConfig)
    after_id: uuid.UUID | None = None


class UpdateViewRequest(BaseModel):
    name: ViewName | None = None
    type: ViewType | None = None
    config: ViewConfig | None = None
    after_id: uuid.UUID | None = None


class ViewResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    type: ViewType
    config: ViewConfig


class DatabaseResponse(BaseModel):
    id: uuid.UUID
    properties: list[PropertyResponse]
    views: list[ViewResponse]


# --- Rows ---


class CreateRowRequest(BaseModel):
    # Chosen by the client, as for pages.
    id: uuid.UUID
    values: dict[uuid.UUID, Any] = Field(default_factory=dict)
    # Manual order: the row it comes after. None: at the end.
    after_id: uuid.UUID | None = None


class SetValueRequest(BaseModel):
    value: Any = None


class RowPerson(BaseModel):
    display_name: str
    avatar_id: uuid.UUID | None


class RowResponse(BaseModel):
    id: uuid.UUID
    database_id: uuid.UUID
    title: str
    icon: str | None
    icon_file_id: uuid.UUID | None
    cover_preset: str | None
    cover_file_id: uuid.UUID | None
    cover_position: int
    created_at: datetime
    updated_at: datetime
    # By property ID. Empty values are left out.
    values: dict[uuid.UUID, Any]
    # For If-Match when changing a value.
    versions: dict[uuid.UUID, int]
    # Formulas and rollups that failed for this row.
    errors: dict[uuid.UUID, str]
    # The titles of the rows that relations point to.
    related: dict[uuid.UUID, str] = {}
    # The people that person properties name.
    people: dict[uuid.UUID, RowPerson] = {}


class GroupFilter(BaseModel):
    """Only the rows of one group: an option, a person, or true/false. None: rows without."""

    property_id: uuid.UUID
    value: uuid.UUID | bool | None


class QueryRequest(BaseModel):
    filter: FilterGroup | None = None
    sorts: list[Sort] = Field(default_factory=list, max_length=MAX_SORTS)
    search: str | None = Field(default=None, max_length=200)
    group: GroupFilter | None = None
    limit: int = Field(default=50, ge=1, le=200)
    cursor: str | None = Field(default=None, max_length=4096)


class GroupsRequest(BaseModel):
    property_id: uuid.UUID
    filter: FilterGroup | None = None
    search: str | None = Field(default=None, max_length=200)


class Group(BaseModel):
    # An option ID, a user ID or a boolean. None: rows without a value.
    value: uuid.UUID | bool | None
    count: int


class GroupsResponse(BaseModel):
    data: list[Group]
