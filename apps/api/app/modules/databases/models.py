"""Databases (ADR-0007): a database is a page, its rows are pages below it, and the values of
their properties are in a table with one column per kind of value."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Double,
    ForeignKey,
    Index,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.ids import new_id

MAX_PROPERTY_NAME = 200
MAX_OPTION_NAME = 100
MAX_VIEW_NAME = 100

PROPERTY_TYPES = (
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
)
VIEW_TYPES = ("table", "board", "list", "gallery", "calendar")

_POSITION = Text(collation="C")


def _one_of(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(value) for value in values)})"


class Property(Base):
    __tablename__ = "database_properties"
    __table_args__ = (
        CheckConstraint(f"char_length(name) BETWEEN 1 AND {MAX_PROPERTY_NAME}", name="name"),
        CheckConstraint(_one_of("type", PROPERTY_TYPES), name="type"),
        # Formulas refer to properties by their name.
        UniqueConstraint("database_id", "name"),
        Index("ix_database_properties_database", "database_id", "position"),
        Index(
            "uq_database_properties_title",
            "database_id",
            unique=True,
            postgresql_where=text("type = 'title'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    database_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pages.id", ondelete="CASCADE"))
    name: Mapped[str]
    type: Mapped[str]
    # What the type needs: number format, related database, formula, and so on (see types.py).
    config: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")
    position: Mapped[str] = mapped_column(_POSITION)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Option(Base):
    """A choice of a select or multi-select property."""

    __tablename__ = "property_options"
    __table_args__ = (
        CheckConstraint(f"char_length(name) BETWEEN 1 AND {MAX_OPTION_NAME}", name="name"),
        UniqueConstraint("property_id", "name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    property_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("database_properties.id", ondelete="CASCADE")
    )
    name: Mapped[str]
    color: Mapped[str] = mapped_column(server_default="default")
    position: Mapped[str] = mapped_column(_POSITION)


class Value(Base):
    """The value of one single-valued property of one row. Computed values are stored too, so
    that rows can be filtered and sorted by them."""

    __tablename__ = "row_values"
    __table_args__ = (
        Index(
            "ix_row_values_number",
            "property_id",
            "value_number",
            "row_id",
            postgresql_where=text("value_number IS NOT NULL"),
        ),
        Index(
            "ix_row_values_date",
            "property_id",
            "value_date",
            "row_id",
            postgresql_where=text("value_date IS NOT NULL"),
        ),
        Index(
            "ix_row_values_option",
            "property_id",
            "value_option_id",
            "row_id",
            postgresql_where=text("value_option_id IS NOT NULL"),
        ),
        Index(
            "ix_row_values_bool",
            "property_id",
            "value_bool",
            "row_id",
            postgresql_where=text("value_bool IS NOT NULL"),
        ),
        Index("ix_row_values_database", "database_id"),
    )

    row_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("pages.id", ondelete="CASCADE"), primary_key=True
    )
    property_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("database_properties.id", ondelete="CASCADE"), primary_key=True
    )
    # The database of the row, for cleaning up and loading a whole database.
    database_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pages.id", ondelete="CASCADE"))
    value_text: Mapped[str | None]
    value_number: Mapped[float | None] = mapped_column(Double)
    value_date: Mapped[datetime | None]
    value_date_end: Mapped[datetime | None]
    # False: only the day counts.
    value_date_has_time: Mapped[bool | None]
    value_bool: Mapped[bool | None]
    value_option_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("property_options.id", ondelete="SET NULL")
    )
    # Why a formula or rollup has no value.
    compute_error: Mapped[str | None]
    version: Mapped[int] = mapped_column(server_default="1")
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


# Filters by text. Written here, because the operator class needs the column itself.
Index(
    "ix_row_values_text",
    Value.property_id,
    func.lower(Value.value_text).label("value_words"),
    Value.row_id,
    postgresql_ops={"value_words": "text_pattern_ops"},
    postgresql_where=text("value_text IS NOT NULL"),
)


class Item(Base):
    """One of the values of a multi-valued property: an option, a person or a related row."""

    __tablename__ = "row_value_items"
    __table_args__ = (
        Index("ix_row_value_items_property", "property_id", "item_id"),
        # Which rows point to a row, for rollups and two-way relations.
        Index("ix_row_value_items_item", "item_id"),
        Index("ix_row_value_items_database", "database_id"),
    )

    row_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("pages.id", ondelete="CASCADE"), primary_key=True
    )
    property_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("database_properties.id", ondelete="CASCADE"), primary_key=True
    )
    # No foreign key: an option, a user or a row, depending on the property.
    item_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    database_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pages.id", ondelete="CASCADE"))
    # The order in which they were chosen.
    position: Mapped[int] = mapped_column(server_default="0")


class View(Base):
    __tablename__ = "database_views"
    __table_args__ = (
        CheckConstraint(f"char_length(name) BETWEEN 1 AND {MAX_VIEW_NAME}", name="name"),
        CheckConstraint(_one_of("type", VIEW_TYPES), name="type"),
        Index("ix_database_views_database", "database_id", "position"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    database_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pages.id", ondelete="CASCADE"))
    name: Mapped[str]
    type: Mapped[str]
    # Filter, sorts, grouping, visible properties and widths (see schemas.ViewConfig).
    config: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")
    position: Mapped[str] = mapped_column(_POSITION)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())
