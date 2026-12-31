import uuid
from collections import defaultdict
from collections.abc import Collection, Iterable, Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Select, Text, Uuid, column, delete, func, or_, select, table, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.databases.models import Item, Option, Property, Value, View
from app.modules.databases.query import pages
from app.modules.databases.types import Cell

# Only the columns that are needed. This module does not know the users or workspaces modules.
_users = table("users", column("id", Uuid), column("display_name", Text), column("avatar_id", Uuid))
_members = table("workspace_members", column("workspace_id", Uuid), column("user_id", Uuid))

ROW_COLUMNS = (
    pages.c.id,
    pages.c.parent_id,
    pages.c.title,
    pages.c.icon,
    pages.c.icon_file_id,
    pages.c.cover_preset,
    pages.c.cover_file_id,
    pages.c.cover_position,
    pages.c.created_at,
    pages.c.updated_at,
)


class DatabaseRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, item: Property | Option | View) -> None:
        self._session.add(item)

    async def delete(self, item: Property | Option | View) -> None:
        await self._session.delete(item)

    async def flush(self) -> None:
        await self._session.flush()

    # --- Properties and options ---

    async def list_properties(self, database_id: uuid.UUID) -> list[Property]:
        rows = await self._session.scalars(
            select(Property)
            .where(Property.database_id == database_id)
            .order_by(Property.position, Property.id)
        )
        return list(rows)

    async def list_properties_of(self, database_ids: Collection[uuid.UUID]) -> list[Property]:
        rows = await self._session.scalars(
            select(Property).where(Property.database_id.in_(database_ids))
        )
        return list(rows)

    async def get_property(self, property_id: uuid.UUID) -> Property | None:
        return await self._session.get(Property, property_id)

    async def lock_property(self, property_id: uuid.UUID) -> Property | None:
        return await self._session.scalar(
            select(Property).where(Property.id == property_id).with_for_update()
        )

    async def list_options(
        self, property_ids: Collection[uuid.UUID]
    ) -> dict[uuid.UUID, list[Option]]:
        found: dict[uuid.UUID, list[Option]] = defaultdict(list)
        if property_ids:
            rows = await self._session.scalars(
                select(Option)
                .where(Option.property_id.in_(property_ids))
                .order_by(Option.position, Option.id)
            )
            for option in rows:
                found[option.property_id].append(option)
        return found

    async def relations_to(self, database_ids: Collection[uuid.UUID]) -> list[Property]:
        """Relation properties, in any database, that point to these databases."""
        rows = await self._session.scalars(
            select(Property).where(
                Property.type == "relation",
                Property.config["database_id"].astext.in_([str(item) for item in database_ids]),
            )
        )
        return list(rows)

    async def rollups_over(self, relation_ids: Collection[uuid.UUID]) -> list[Property]:
        if not relation_ids:
            return []
        rows = await self._session.scalars(
            select(Property).where(
                Property.type == "rollup",
                Property.config["relation_property_id"].astext.in_(
                    [str(item) for item in relation_ids]
                ),
            )
        )
        return list(rows)

    async def rollups_of_target(self, property_ids: Collection[uuid.UUID]) -> list[Property]:
        """Rollups that show one of these properties."""
        if not property_ids:
            return []
        rows = await self._session.scalars(
            select(Property).where(
                Property.type == "rollup",
                Property.config["target_property_id"].astext.in_(
                    [str(item) for item in property_ids]
                ),
            )
        )
        return list(rows)

    # --- Views ---

    async def list_views(self, database_id: uuid.UUID) -> list[View]:
        rows = await self._session.scalars(
            select(View).where(View.database_id == database_id).order_by(View.position, View.id)
        )
        return list(rows)

    async def get_view(self, view_id: uuid.UUID) -> View | None:
        return await self._session.get(View, view_id)

    async def count(self, model: type[Property] | type[View], database_id: uuid.UUID) -> int:
        return (
            await self._session.scalar(
                select(func.count()).select_from(model).where(model.database_id == database_id)
            )
        ) or 0

    # --- Values ---

    async def load_cells(
        self, row_ids: Collection[uuid.UUID], property_ids: Collection[uuid.UUID]
    ) -> dict[tuple[uuid.UUID, uuid.UUID], Value]:
        if not row_ids or not property_ids:
            return {}
        rows = await self._session.scalars(
            select(Value).where(Value.row_id.in_(row_ids), Value.property_id.in_(property_ids))
        )
        return {(value.row_id, value.property_id): value for value in rows}

    async def load_items(
        self, row_ids: Collection[uuid.UUID], property_ids: Collection[uuid.UUID]
    ) -> dict[tuple[uuid.UUID, uuid.UUID], list[uuid.UUID]]:
        found: dict[tuple[uuid.UUID, uuid.UUID], list[uuid.UUID]] = defaultdict(list)
        if row_ids and property_ids:
            rows = await self._session.execute(
                select(Item.row_id, Item.property_id, Item.item_id)
                .where(Item.row_id.in_(row_ids), Item.property_id.in_(property_ids))
                .order_by(Item.position, Item.item_id)
            )
            for row_id, property_id, item_id in rows:
                found[row_id, property_id].append(item_id)
        return found

    async def write_cell(
        self,
        *,
        row_id: uuid.UUID,
        property_id: uuid.UUID,
        database_id: uuid.UUID,
        cell: Cell,
        error: str | None = None,
        by: uuid.UUID | None = None,
    ) -> int:
        """Store or replace a value. Returns its new version."""
        columns: dict[str, Any] = {
            "value_text": cell.text,
            "value_number": cell.number,
            "value_date": cell.date,
            "value_date_end": cell.date_end,
            "value_date_has_time": cell.has_time,
            "value_bool": cell.flag,
            "value_option_id": cell.option_id,
            "compute_error": error,
            "updated_by": by,
            "updated_at": datetime.now(UTC),
        }
        inserting = insert(Value).values(
            row_id=row_id, property_id=property_id, database_id=database_id, **columns
        )
        statement = inserting.on_conflict_do_update(
            index_elements=[Value.row_id, Value.property_id],
            set_={**columns, "version": Value.version + 1},
        ).returning(Value.version)
        version: int = (await self._session.execute(statement)).scalar_one()
        return version

    async def get_version(self, row_id: uuid.UUID, property_id: uuid.UUID) -> int | None:
        return await self._session.scalar(
            select(Value.version).where(Value.row_id == row_id, Value.property_id == property_id)
        )

    async def set_items(
        self,
        *,
        row_id: uuid.UUID,
        property_id: uuid.UUID,
        database_id: uuid.UUID,
        items: Sequence[uuid.UUID],
    ) -> None:
        await self._session.execute(
            delete(Item).where(Item.row_id == row_id, Item.property_id == property_id)
        )
        if items:
            await self._session.execute(
                insert(Item),
                [
                    {
                        "row_id": row_id,
                        "property_id": property_id,
                        "item_id": item,
                        "database_id": database_id,
                        "position": index,
                    }
                    for index, item in enumerate(items)
                ],
            )

    async def link(
        self,
        property_id: uuid.UUID,
        database_id: uuid.UUID,
        pairs: Iterable[tuple[uuid.UUID, uuid.UUID]],
    ) -> None:
        """Add (row, item) pairs that are missing, at the end."""
        rows = [
            {
                "row_id": row_id,
                "property_id": property_id,
                "item_id": item_id,
                "database_id": database_id,
                "position": 1_000_000,
            }
            for row_id, item_id in pairs
        ]
        if rows:
            await self._session.execute(insert(Item).on_conflict_do_nothing(), rows)

    async def unlink(
        self, property_id: uuid.UUID, pairs: Iterable[tuple[uuid.UUID, uuid.UUID]]
    ) -> None:
        conditions = [and_pair(row_id, item_id) for row_id, item_id in pairs]
        if conditions:
            await self._session.execute(
                delete(Item).where(Item.property_id == property_id, or_(*conditions))
            )

    async def remove_items(self, property_id: uuid.UUID, item_ids: Collection[uuid.UUID]) -> None:
        if item_ids:
            await self._session.execute(
                delete(Item).where(Item.property_id == property_id, Item.item_id.in_(item_ids))
            )

    async def delete_values(self, property_id: uuid.UUID) -> None:
        await self._session.execute(delete(Value).where(Value.property_id == property_id))
        await self._session.execute(delete(Item).where(Item.property_id == property_id))

    async def clear_option(self, property_id: uuid.UUID, option_ids: Collection[uuid.UUID]) -> None:
        if option_ids:
            await self._session.execute(
                update(Value)
                .where(Value.property_id == property_id, Value.value_option_id.in_(option_ids))
                .values(value_option_id=None)
            )

    async def rows_pointing_to(
        self, relation_ids: Collection[uuid.UUID], row_ids: Collection[uuid.UUID]
    ) -> dict[uuid.UUID, set[uuid.UUID]]:
        """Rows that relate to these rows, by their database."""
        found: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
        if relation_ids and row_ids:
            rows = await self._session.execute(
                select(Item.database_id, Item.row_id).where(
                    Item.property_id.in_(relation_ids), Item.item_id.in_(row_ids)
                )
            )
            for database_id, row_id in rows:
                found[database_id].add(row_id)
        return found

    # --- Rows ---

    async def list_row_ids(self, database_id: uuid.UUID) -> list[uuid.UUID]:
        """Also those in the trash, so that their values stay right when they come back."""
        rows = await self._session.scalars(
            select(pages.c.id).where(pages.c.parent_id == database_id, pages.c.kind == "row")
        )
        return list(rows)

    async def filter_rows(
        self, database_id: uuid.UUID, row_ids: Collection[uuid.UUID]
    ) -> set[uuid.UUID]:
        """Those that are rows of this database."""
        if not row_ids:
            return set()
        rows = await self._session.scalars(
            select(pages.c.id).where(
                pages.c.id.in_(row_ids),
                pages.c.parent_id == database_id,
                pages.c.kind == "row",
            )
        )
        return set(rows)

    async def get_row(self, row_id: uuid.UUID) -> Mapping[str, Any] | None:
        row = (
            await self._session.execute(
                select(*ROW_COLUMNS).where(pages.c.id == row_id, pages.c.kind == "row")
            )
        ).first()
        return None if row is None else dict(row._mapping)

    async def titles(self, page_ids: Collection[uuid.UUID]) -> dict[uuid.UUID, str]:
        if not page_ids:
            return {}
        rows = await self._session.execute(
            select(pages.c.id, pages.c.title).where(pages.c.id.in_(page_ids))
        )
        return dict(rows.tuples())

    async def set_title(self, row_id: uuid.UUID, title: str, by: uuid.UUID) -> None:
        await self._session.execute(
            update(pages)
            .where(pages.c.id == row_id)
            .values(title=title, updated_by=by, updated_at=datetime.now(UTC))
        )

    async def touch(self, row_id: uuid.UUID) -> None:
        await self._session.execute(
            update(pages).where(pages.c.id == row_id).values(updated_at=datetime.now(UTC))
        )

    async def user_names(self, user_ids: Collection[uuid.UUID]) -> dict[uuid.UUID, str]:
        if not user_ids:
            return {}
        rows = await self._session.execute(
            select(_users.c.id, _users.c.display_name).where(_users.c.id.in_(user_ids))
        )
        return dict(rows.tuples())

    async def people(
        self, user_ids: Collection[uuid.UUID]
    ) -> dict[uuid.UUID, tuple[str, uuid.UUID | None]]:
        """Names and pictures."""
        if not user_ids:
            return {}
        rows = await self._session.execute(
            select(_users.c.id, _users.c.display_name, _users.c.avatar_id).where(
                _users.c.id.in_(user_ids)
            )
        )
        return {user_id: (name, avatar_id) for user_id, name, avatar_id in rows.tuples()}

    async def members(
        self, workspace_id: uuid.UUID, user_ids: Collection[uuid.UUID]
    ) -> set[uuid.UUID]:
        if not user_ids:
            return set()
        rows = await self._session.scalars(
            select(_members.c.user_id).where(
                _members.c.workspace_id == workspace_id, _members.c.user_id.in_(user_ids)
            )
        )
        return set(rows)

    async def execute_rows(self, statement: Select[*tuple[Any, ...]]) -> list[Mapping[str, Any]]:
        return [dict(row._mapping) for row in await self._session.execute(statement)]

    async def scalars(self, statement: Select[*tuple[Any, ...]]) -> list[Any]:
        return list(await self._session.scalars(statement))

    # --- Copies ---

    async def copy_values(
        self,
        rows: Mapping[uuid.UUID, uuid.UUID],
        properties: Mapping[uuid.UUID, uuid.UUID],
        options: Mapping[uuid.UUID, uuid.UUID],
        databases: Mapping[uuid.UUID, uuid.UUID],
    ) -> None:
        """Copy the values of rows (keys) to new rows (values). Properties, options and related
        rows that were copied too are replaced by their copies."""
        if not rows:
            return
        cells = await self._session.scalars(select(Value).where(Value.row_id.in_(rows)))
        values = [
            {
                **{key: getattr(cell, key) for key in _VALUE_COLUMNS},
                "row_id": rows[cell.row_id],
                "property_id": properties.get(cell.property_id, cell.property_id),
                "database_id": databases.get(cell.database_id, cell.database_id),
                "value_option_id": options.get(cell.value_option_id, cell.value_option_id)
                if cell.value_option_id
                else None,
            }
            for cell in cells
        ]
        if values:
            await self._session.execute(insert(Value), values)
        items = await self._session.scalars(select(Item).where(Item.row_id.in_(rows)))
        copied = [
            {
                "row_id": rows[item.row_id],
                "property_id": properties.get(item.property_id, item.property_id),
                "database_id": databases.get(item.database_id, item.database_id),
                "item_id": rows.get(item.item_id, options.get(item.item_id, item.item_id)),
                "position": item.position,
            }
            for item in items
        ]
        if copied:
            await self._session.execute(insert(Item).on_conflict_do_nothing(), copied)


_VALUE_COLUMNS = (
    "value_text",
    "value_number",
    "value_date",
    "value_date_end",
    "value_date_has_time",
    "value_bool",
    "compute_error",
    "updated_by",
)


def and_pair(row_id: uuid.UUID, item_id: uuid.UUID) -> Any:
    return (Item.row_id == row_id) & (Item.item_id == item_id)
