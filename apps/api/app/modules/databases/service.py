"""Databases. Whoever calls this has checked the access (see pages/databases.py)."""

import json
import uuid
from collections import deque
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import and_, distinct, false, func, not_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict, PreconditionFailed, ValidationFailed
from app.core.ids import new_id
from app.core.jobs import Jobs
from app.core.ordering import key_between
from app.modules.databases.compute import Analysis, Computer, Schema, cell_of
from app.modules.databases.formula import rename_property
from app.modules.databases.models import Item, Option, Property, Value, View
from app.modules.databases.query import (
    PropertyInfo,
    after,
    can_group,
    compile_filter,
    cursor_after,
    in_group,
    order_by,
    pages,
    rows_of,
    search,
    sort_keys,
    with_sort_values,
)
from app.modules.databases.repository import ROW_COLUMNS, DatabaseRepository
from app.modules.databases.schemas import (
    MAX_PROPERTIES,
    MAX_VIEWS,
    CreatePropertyRequest,
    CreateViewRequest,
    Group,
    GroupsRequest,
    OptionInput,
    OptionResponse,
    PropertyResponse,
    QueryRequest,
    RelationConfig,
    RowPerson,
    RowResponse,
    UpdatePropertyRequest,
    UpdateViewRequest,
    ViewConfig,
    ViewResponse,
)
from app.modules.databases.types import (
    COMPUTED,
    MULTI,
    Cell,
    cell_to_json,
    config_of,
    convert,
    parse_items,
    parse_single,
    validate_config,
)

RECOMPUTE_TASK = "databases.recompute"
# Larger databases are computed again by a worker.
SYNC_ROWS = 1000
# How far a change travels through rollups of rollups.
MAX_DEPTH = 4


@dataclass(frozen=True, slots=True)
class CopiedPage:
    source_id: uuid.UUID
    copy_id: uuid.UUID
    kind: str


class DatabaseService:
    def __init__(self, session: AsyncSession, *, jobs: Jobs | None = None) -> None:
        self._session = session
        self._repository = DatabaseRepository(session)
        self._computer = Computer(self._repository)
        self._jobs = jobs

    # --- The schema ---

    async def create_defaults(self, database_id: uuid.UUID, created_by: uuid.UUID) -> None:
        """A new database has a title, tags and a table."""
        name = Property(
            id=new_id(),
            database_id=database_id,
            name="Name",
            type="title",
            config={},
            position=key_between(None, None),
        )
        tags = Property(
            id=new_id(),
            database_id=database_id,
            name="Tags",
            type="multi_select",
            config={},
            position=key_between(name.position, None),
        )
        view = View(
            id=new_id(),
            database_id=database_id,
            name="Table",
            type="table",
            config=ViewConfig().model_dump(mode="json"),
            position=key_between(None, None),
            created_by=created_by,
        )
        for item in (name, tags, view):
            self._repository.add(item)
        await self._repository.flush()

    async def describe(
        self, database_id: uuid.UUID
    ) -> tuple[list[PropertyResponse], list[ViewResponse]]:
        schema = await self._computer.schema(database_id)
        analysis = await self._computer.analyze(database_id)
        views = await self._repository.list_views(database_id)
        return [self._describe(schema, analysis, item) for item in schema.properties], [
            ViewResponse.model_validate(view) for view in views
        ]

    def _describe(self, schema: Schema, analysis: Analysis, item: Property) -> PropertyResponse:
        result_type: Any = analysis.result_types.get(item.id)
        return PropertyResponse(
            id=item.id,
            name=item.name,
            type=item.type,
            config=item.config,
            options=[
                OptionResponse.model_validate(option) for option in schema.options.get(item.id, [])
            ],
            result_type=result_type,
            problem=analysis.problems.get(item.id),
        )

    async def get_property(self, property_id: uuid.UUID) -> Property | None:
        return await self._repository.get_property(property_id)

    async def get_view(self, view_id: uuid.UUID) -> View | None:
        return await self._repository.get_view(view_id)

    async def add_property(
        self, database_id: uuid.UUID, body: CreatePropertyRequest, *, database_title: str
    ) -> PropertyResponse:
        if body.type == "title":
            raise ValidationFailed("A database has one title property.", code="one_title")
        schema = await self._computer.schema(database_id)
        if len(schema.properties) >= MAX_PROPERTIES:
            raise Conflict(
                f"A database can have at most {MAX_PROPERTIES} properties.",
                code="too_many_properties",
            )
        self._check_name(schema, body.name)
        config = validate_config(body.type, body.config)
        item = Property(
            id=new_id(),
            database_id=database_id,
            name=body.name,
            type=body.type,
            config=config,
            position=self._position_after(schema.properties, body.after_id),
        )
        self._repository.add(item)
        await self._repository.flush()
        if body.type in ("select", "multi_select"):
            await self._replace_options(item, body.options)
        if body.type == "relation" and body.paired_name is not None:
            await self._pair(item, body.paired_name, database_title)
        await self._check_computed(item)
        if body.type in COMPUTED:
            await self.refresh_database(database_id)
        return await self._describe_one(item)

    async def _pair(self, item: Property, name: str, database_title: str) -> None:
        """The other side of a two-way relation."""
        config = config_of(RelationConfig, item.config)
        other = await self._computer.schema(config.database_id)
        if len(other.properties) >= MAX_PROPERTIES:
            raise Conflict(
                "The related database has too many properties.", code="too_many_properties"
            )
        taken = {prop.name for prop in other.properties}
        paired_name = name or f"Related to {database_title or 'Untitled'}"
        candidate, number = paired_name, 2
        while candidate in taken:
            candidate, number = f"{paired_name} {number}", number + 1
        paired = Property(
            id=new_id(),
            database_id=config.database_id,
            name=candidate[:200],
            type="relation",
            config={"database_id": str(item.database_id), "paired_property_id": str(item.id)},
            position=self._position_after(other.properties, None),
        )
        self._repository.add(paired)
        item.config = {**item.config, "paired_property_id": str(paired.id)}
        await self._repository.flush()
        self._computer.forget(config.database_id)

    async def update_property(
        self, item: Property, body: UpdatePropertyRequest
    ) -> PropertyResponse:
        schema = await self._computer.schema(item.database_id)
        given = body.model_fields_set
        if body.name is not None and body.name != item.name:
            self._check_name(schema, body.name, ignore=item.id)
            for formula in schema.properties:
                if formula.type == "formula":
                    expression = rename_property(
                        formula.config.get("expression", ""), item.name, body.name
                    )
                    formula.config = {**formula.config, "expression": expression}
            item.name = body.name
        if body.type is not None and body.type != item.type:
            if "title" in (body.type, item.type):
                raise ValidationFailed(
                    "The title property cannot change its type.", code="one_title"
                )
            await self._change_type(schema, item, body.type, body.config or {})
        elif body.config is not None:
            config = validate_config(item.type, body.config)
            if item.type == "relation" and config["database_id"] != item.config.get("database_id"):
                raise ValidationFailed(
                    "A relation cannot point to another database. Add a new one.",
                    code="invalid_config",
                )
            if item.type == "relation":
                config["paired_property_id"] = item.config.get("paired_property_id")
            item.config = config
        if body.options is not None and item.type in ("select", "multi_select"):
            await self._replace_options(item, body.options)
        if "after_id" in given:
            others = [prop for prop in schema.properties if prop.id != item.id]
            item.position = (
                key_between(None, others[0].position if others else None)
                if body.after_id == item.id
                else self._position_after(others, body.after_id)
            )
        await self._repository.flush()
        self._computer.forget(item.database_id)
        await self._check_computed(item)
        if given & {"name", "type", "config", "options"}:
            await self.refresh_database(item.database_id)
        return await self._describe_one(item)

    async def delete_property(self, item: Property) -> None:
        if item.type == "title":
            raise Conflict("The title property cannot be deleted.", code="one_title")
        await self._unpair(item)
        await self._repository.delete(item)
        await self._repository.flush()
        self._computer.forget(item.database_id)
        await self.refresh_database(item.database_id)

    async def _unpair(self, item: Property) -> None:
        paired_id = item.config.get("paired_property_id") if item.type == "relation" else None
        if paired_id is None:
            return
        paired = await self._repository.get_property(uuid.UUID(paired_id))
        if paired is not None:
            await self._repository.delete(paired)
            self._computer.forget(paired.database_id)

    async def _change_type(
        self, schema: Schema, item: Property, new_type: str, config: Mapping[str, Any]
    ) -> None:
        """Convert the values that can be converted. The others are dropped."""
        config = validate_config(new_type, config)
        rows = await self._repository.list_row_ids(item.database_id)
        analysis = await self._computer.analyze(item.database_id)
        old = (
            await self._computer.results(schema, rows, [item], analysis)
            if new_type not in COMPUTED
            else {}
        )
        await self._unpair(item)
        await self._repository.delete_values(item.id)
        keep_options = new_type in ("select", "multi_select") and item.type in (
            "select",
            "multi_select",
        )
        if not keep_options:
            for option in schema.options.get(item.id, []):
                await self._repository.delete(option)
        item.type, item.config = new_type, config
        await self._repository.flush()
        options = (
            {option.name: option for option in schema.options.get(item.id, [])}
            if keep_options
            else {}
        )
        for row in rows:
            converted = convert(old.get(row, {}).get(item.id), new_type) if old else None
            if converted is None:
                continue
            if isinstance(converted, Cell):
                await self._repository.write_cell(
                    row_id=row, property_id=item.id, database_id=item.database_id, cell=converted
                )
                continue
            ids = []
            for name in converted:
                if name not in options:
                    if len(options) >= 500:
                        continue
                    options[name] = Option(
                        id=new_id(),
                        property_id=item.id,
                        name=name,
                        color="default",
                        position=key_between(_last(options), None),
                    )
                    self._repository.add(options[name])
                ids.append(options[name].id)
            await self._repository.flush()
            if new_type == "select":
                await self._repository.write_cell(
                    row_id=row,
                    property_id=item.id,
                    database_id=item.database_id,
                    cell=Cell(option_id=ids[0]),
                )
            else:
                await self._repository.set_items(
                    row_id=row, property_id=item.id, database_id=item.database_id, items=ids
                )

    async def _replace_options(self, item: Property, options: Sequence[OptionInput]) -> None:
        existing = (await self._repository.list_options([item.id])).get(item.id, [])
        by_id = {option.id: option for option in existing}
        names = [option.name for option in options]
        if len(set(names)) != len(names):
            raise ValidationFailed("Two options have the same name.", code="duplicate_option")
        kept: set[uuid.UUID] = set()
        # Rename to free names first, so that swapping two names works.
        for option in existing:
            option.name = f"__{option.id}"
        await self._repository.flush()
        position: str | None = None
        for given in options:
            position = key_between(position, None)
            found = by_id.get(given.id) if given.id else None
            option = found or Option(id=given.id or new_id(), property_id=item.id)
            if found is None:
                self._repository.add(option)
            option.name, option.color, option.position = given.name, given.color, position
            kept.add(option.id)
        removed = [option for option in existing if option.id not in kept]
        await self._repository.remove_items(item.id, [option.id for option in removed])
        await self._repository.clear_option(item.id, [option.id for option in removed])
        for option in removed:
            await self._repository.delete(option)
        await self._repository.flush()
        self._computer.forget(item.database_id)

    async def _check_computed(self, item: Property) -> None:
        """Formulas and rollups that cannot work are refused, with the reason."""
        if item.type not in COMPUTED:
            return
        self._computer.forget(item.database_id)
        analysis = await self._computer.analyze(item.database_id)
        if item.id in analysis.problems:
            code = "invalid_formula" if item.type == "formula" else "invalid_rollup"
            raise ValidationFailed(analysis.problems[item.id], code=code)

    async def _describe_one(self, item: Property) -> PropertyResponse:
        self._computer.forget(item.database_id)
        schema = await self._computer.schema(item.database_id)
        analysis = await self._computer.analyze(item.database_id)
        return self._describe(schema, analysis, schema.by_id[item.id])

    @staticmethod
    def _check_name(schema: Schema, name: str, ignore: uuid.UUID | None = None) -> None:
        if any(prop.name == name and prop.id != ignore for prop in schema.properties):
            raise Conflict(f'There is a property "{name}" already.', code="name_taken")

    @staticmethod
    def _position_after(items: Sequence[Property | View], after_id: uuid.UUID | None) -> str:
        positions = [item.position for item in items]
        if after_id is None:
            return key_between(positions[-1] if positions else None, None)
        index = next((i for i, item in enumerate(items) if item.id == after_id), len(items) - 1)
        low = positions[index] if positions else None
        high = positions[index + 1] if index + 1 < len(positions) else None
        return key_between(low, high)

    # --- Views ---

    async def add_view(
        self, database_id: uuid.UUID, body: CreateViewRequest, created_by: uuid.UUID
    ) -> ViewResponse:
        views = await self._repository.list_views(database_id)
        if len(views) >= MAX_VIEWS:
            raise Conflict(f"A database can have at most {MAX_VIEWS} views.", code="too_many_views")
        view = View(
            id=new_id(),
            database_id=database_id,
            name=body.name,
            type=body.type,
            config=body.config.model_dump(mode="json"),
            position=self._position_after(views, body.after_id),
            created_by=created_by,
        )
        self._repository.add(view)
        await self._repository.flush()
        return ViewResponse.model_validate(view)

    async def update_view(self, view: View, body: UpdateViewRequest) -> ViewResponse:
        if body.name is not None:
            view.name = body.name
        if body.type is not None:
            view.type = body.type
        if body.config is not None:
            view.config = body.config.model_dump(mode="json")
        if "after_id" in body.model_fields_set:
            others = [
                item
                for item in await self._repository.list_views(view.database_id)
                if item.id != view.id
            ]
            view.position = (
                key_between(None, others[0].position if others else None)
                if body.after_id == view.id
                else self._position_after(others, body.after_id)
            )
        view.updated_at = datetime.now(UTC)
        await self._repository.flush()
        return ViewResponse.model_validate(view)

    async def delete_view(self, view: View) -> None:
        if await self._repository.count(View, view.database_id) <= 1:
            raise Conflict("A database needs at least one view.", code="last_view")
        await self._repository.delete(view)

    # --- Values ---

    async def set_values(
        self,
        *,
        database_id: uuid.UUID,
        workspace_id: uuid.UUID,
        row_id: uuid.UUID,
        values: Mapping[uuid.UUID, Any],
        by: uuid.UUID,
        expected_version: int | None = None,
    ) -> dict[uuid.UUID, set[uuid.UUID]]:
        """Values other than the title. Returns the rows of other databases that changed."""
        schema = await self._computer.schema(database_id)
        changed: dict[uuid.UUID, set[uuid.UUID]] = {database_id: {row_id}}
        for property_id, raw in values.items():
            item = schema.by_id.get(property_id)
            if item is None:
                raise ValidationFailed("This property does not exist.", code="unknown_property")
            if item.type in COMPUTED or item.type == "title":
                raise ValidationFailed(f"{item.type} values cannot be set here.", code="read_only")
            if item.type in MULTI:
                for other, rows in (
                    await self._set_items(schema, workspace_id, row_id, item, raw)
                ).items():
                    changed.setdefault(other, set()).update(rows)
                continue
            if expected_version is not None:
                current = await self._repository.get_version(row_id, item.id) or 0
                if current != expected_version:
                    raise PreconditionFailed(
                        "Someone else changed this value. Look at it again.", code="value_changed"
                    )
            cell = parse_single(
                item.type, raw, [option.id for option in schema.options.get(item.id, [])]
            )
            await self._repository.write_cell(
                row_id=row_id, property_id=item.id, database_id=database_id, cell=cell, by=by
            )
        await self._repository.touch(row_id)
        return changed

    async def _set_items(
        self, schema: Schema, workspace_id: uuid.UUID, row_id: uuid.UUID, item: Property, raw: Any
    ) -> dict[uuid.UUID, set[uuid.UUID]]:
        options = [option.id for option in schema.options.get(item.id, [])]
        items = parse_items(item.type, raw, options)
        changed: dict[uuid.UUID, set[uuid.UUID]] = {}
        if item.type == "person":
            unknown = set(items) - await self._repository.members(workspace_id, items)
            if unknown:
                raise ValidationFailed(
                    "Only members of the workspace can be chosen.", code="invalid_value"
                )
        if item.type == "relation":
            config = config_of(RelationConfig, item.config)
            found = await self._repository.filter_rows(config.database_id, items)
            if found != set(items):
                raise ValidationFailed("A related row does not exist.", code="invalid_value")
            before = set(
                (await self._repository.load_items([row_id], [item.id])).get((row_id, item.id), [])
            )
            if config.paired_property_id is not None:
                added, removed = set(items) - before, before - set(items)
                await self._repository.link(
                    config.paired_property_id, config.database_id, [(row, row_id) for row in added]
                )
                await self._repository.unlink(
                    config.paired_property_id, [(row, row_id) for row in removed]
                )
            changed[config.database_id] = before | set(items)
        await self._repository.set_items(
            row_id=row_id, property_id=item.id, database_id=schema.database_id, items=items
        )
        return changed

    # --- Computing again ---

    async def refresh(self, changes: Mapping[uuid.UUID, Collection[uuid.UUID]]) -> None:
        """Compute formulas and rollups of these rows again, and of the rows that show them."""
        pending = deque((database_id, set(rows), 0) for database_id, rows in changes.items())
        done: set[tuple[uuid.UUID, uuid.UUID]] = set()
        while pending:
            database_id, rows, depth = pending.popleft()
            rows = {row for row in rows if (database_id, row) not in done}
            if not rows:
                continue
            done |= {(database_id, row) for row in rows}
            await self._computer.recompute(database_id, rows)
            if depth < MAX_DEPTH:
                for other, other_rows in (
                    await self._computer.dependents(database_id, rows)
                ).items():
                    pending.append((other, other_rows, depth + 1))

    async def refresh_database(self, database_id: uuid.UUID) -> None:
        rows = await self._repository.list_row_ids(database_id)
        if len(rows) > SYNC_ROWS and self._jobs is not None:
            self._jobs.enqueue(self._session, RECOMPUTE_TASK, str(database_id))
            return
        await self.refresh({database_id: rows})

    async def refresh_all(self, database_id: uuid.UUID) -> None:
        """For the worker."""
        rows = await self._repository.list_row_ids(database_id)
        for start in range(0, len(rows), SYNC_ROWS):
            await self.refresh({database_id: rows[start : start + SYNC_ROWS]})

    # --- Reading rows ---

    async def get_rows(
        self, database_id: uuid.UUID, row_ids: Sequence[uuid.UUID]
    ) -> list[RowResponse]:
        rows = await self._repository.execute_rows(
            select(*ROW_COLUMNS).where(pages.c.id.in_(row_ids), pages.c.kind == "row")
        )
        order = {row_id: index for index, row_id in enumerate(row_ids)}
        rows.sort(key=lambda row: order[row["id"]])
        return await self._responses(database_id, rows)

    async def _responses(
        self, database_id: uuid.UUID, rows: Sequence[Mapping[str, Any]]
    ) -> list[RowResponse]:
        schema = await self._computer.schema(database_id)
        analysis = await self._computer.analyze(database_id)
        row_ids = [row["id"] for row in rows]
        single = [
            item.id for item in schema.properties if item.type not in MULTI and item.type != "title"
        ]
        multi = [item.id for item in schema.properties if item.type in MULTI]
        cells = await self._repository.load_cells(row_ids, single)
        items = await self._repository.load_items(row_ids, multi)
        relations = {item.id for item in schema.properties if item.type == "relation"}
        persons = {item.id for item in schema.properties if item.type == "person"}
        people = await self._repository.people(
            {
                value
                for (_, property_id), found in items.items()
                if property_id in persons
                for value in found
            }
        )
        titles = await self._repository.titles(
            {
                value
                for (_, property_id), found in items.items()
                if property_id in relations
                for value in found
            }
        )
        out = []
        for row in rows:
            values: dict[uuid.UUID, Any] = {}
            versions: dict[uuid.UUID, int] = {}
            errors: dict[uuid.UUID, str] = {}
            for item in schema.properties:
                if item.type == "title":
                    values[item.id] = row["title"]
                    continue
                if item.type in MULTI:
                    found = items.get((row["id"], item.id))
                    if found:
                        values[item.id] = [str(value) for value in found]
                    continue
                stored = cells.get((row["id"], item.id))
                if stored is None:
                    continue
                versions[item.id] = stored.version
                if stored.compute_error:
                    errors[item.id] = stored.compute_error
                value = cell_to_json(item.type, cell_of(stored), analysis.result_types.get(item.id))
                if value is not None:
                    values[item.id] = value
            out.append(
                RowResponse(
                    id=row["id"],
                    database_id=database_id,
                    title=row["title"],
                    icon=row["icon"],
                    icon_file_id=row["icon_file_id"],
                    cover_preset=row["cover_preset"],
                    cover_file_id=row["cover_file_id"],
                    cover_position=row["cover_position"],
                    created_at=row["created_at"],
                    updated_at=row["updated_at"],
                    values=values,
                    versions=versions,
                    errors=errors,
                    related={
                        value: titles.get(value, "")
                        for property_id in relations
                        for value in items.get((row["id"], property_id), ())
                    },
                    people={
                        value: RowPerson(display_name=people[value][0], avatar_id=people[value][1])
                        for property_id in persons
                        for value in items.get((row["id"], property_id), ())
                        if value in people
                    },
                )
            )
        return out

    async def _infos(self, database_id: uuid.UUID) -> dict[uuid.UUID, PropertyInfo]:
        schema = await self._computer.schema(database_id)
        analysis = await self._computer.analyze(database_id)
        return {
            item.id: PropertyInfo(item.id, item.type, analysis.result_types.get(item.id))
            for item in schema.properties
        }

    async def query(
        self, workspace_id: uuid.UUID, database_id: uuid.UUID, request: QueryRequest
    ) -> tuple[list[RowResponse], str | None]:
        infos = await self._infos(database_id)
        conditions = [rows_of(workspace_id, database_id), search(request.search)]
        if request.filter is not None:
            conditions.append(compile_filter(request.filter, infos))
        if request.group is not None:
            info = infos.get(request.group.property_id)
            if info is None or not can_group(info):
                raise ValidationFailed(
                    "Rows cannot be grouped by this property.", code="invalid_group"
                )
            conditions.append(in_group(request.group, info))
        keys = sort_keys(request.sorts, infos)
        statement = with_sort_values(select(*ROW_COLUMNS).where(*conditions), keys)
        if request.cursor is not None:
            statement = statement.where(after(keys, request.cursor))
        statement = statement.order_by(*order_by(keys)).limit(request.limit + 1)
        rows = await self._repository.execute_rows(statement)
        cursor = None
        if len(rows) > request.limit:
            rows = rows[: request.limit]
            cursor = cursor_after(keys, rows[-1])
        return await self._responses(database_id, rows), cursor

    async def groups(
        self, workspace_id: uuid.UUID, database_id: uuid.UUID, request: GroupsRequest
    ) -> list[Group]:
        infos = await self._infos(database_id)
        info = infos.get(request.property_id)
        if info is None or not can_group(info):
            raise ValidationFailed("Rows cannot be grouped by this property.", code="invalid_group")
        conditions = [rows_of(workspace_id, database_id), search(request.search)]
        if request.filter is not None:
            conditions.append(compile_filter(request.filter, infos))
        base = and_(*conditions)
        if info.type in ("multi_select", "person"):
            on = and_(Item.row_id == pages.c.id, Item.property_id == info.id)
            grouped = await self._repository.execute_rows(
                select(Item.item_id.label("value"), func.count(distinct(pages.c.id)).label("count"))
                .select_from(pages)
                .join(Item, on)
                .where(base)
                .group_by(Item.item_id)
            )
            empty = await self._repository.scalars(
                select(func.count())
                .select_from(pages)
                .where(base, not_(select(Item.row_id).where(on).exists()))
            )
            groups = [Group(value=row["value"], count=row["count"]) for row in grouped]
            if empty and empty[0]:
                groups.append(Group(value=None, count=empty[0]))
            return groups
        on_value = and_(Value.row_id == pages.c.id, Value.property_id == info.id)
        column = (
            Value.value_option_id
            if info.type == "select"
            else func.coalesce(Value.value_bool, false())
        )
        rows = await self._repository.execute_rows(
            select(column.label("value"), func.count().label("count"))
            .select_from(pages)
            .outerjoin(Value, on_value)
            .where(base)
            .group_by(column)
        )
        return [Group(value=row["value"], count=row["count"]) for row in rows]

    # --- Copies ---

    async def copy(self, copied: Sequence[CopiedPage]) -> None:
        """After pages were duplicated: their databases, and the values of their rows."""
        databases = {item.source_id: item.copy_id for item in copied if item.kind == "database"}
        rows = {item.source_id: item.copy_id for item in copied if item.kind == "row"}
        properties: dict[uuid.UUID, uuid.UUID] = {}
        options: dict[uuid.UUID, uuid.UUID] = {}
        sources = await self._repository.list_properties_of(list(databases))
        all_options = await self._repository.list_options([item.id for item in sources])
        for item in sources:
            properties[item.id] = new_id()
            for option in all_options.get(item.id, []):
                options[option.id] = new_id()
        ids = {str(old): str(new) for old, new in {**properties, **options, **databases}.items()}
        for item in sources:
            config = dict(item.config)
            if item.type == "relation":
                target = config["database_id"]
                config["database_id"] = ids.get(target, target)
                paired = config.get("paired_property_id")
                config["paired_property_id"] = ids.get(paired) if paired else None
            elif item.type == "rollup":
                config = {
                    key: ids.get(value, value) if isinstance(value, str) else value
                    for key, value in config.items()
                }
            self._repository.add(
                Property(
                    id=properties[item.id],
                    database_id=databases[item.database_id],
                    name=item.name,
                    type=item.type,
                    config=config,
                    position=item.position,
                )
            )
        await self._repository.flush()
        for item in sources:
            for option in all_options.get(item.id, []):
                self._repository.add(
                    Option(
                        id=options[option.id],
                        property_id=properties[item.id],
                        name=option.name,
                        color=option.color,
                        position=option.position,
                    )
                )
        for database_id, copy_id in databases.items():
            for view in await self._repository.list_views(database_id):
                config = json.loads(_replace_ids(json.dumps(view.config), ids))
                self._repository.add(
                    View(
                        id=new_id(),
                        database_id=copy_id,
                        name=view.name,
                        type=view.type,
                        config=config,
                        position=view.position,
                        created_by=view.created_by,
                    )
                )
        await self._repository.flush()
        await self._repository.copy_values(rows, properties, options, databases)


def _replace_ids(text: str, ids: Mapping[str, str]) -> str:
    for old, new in ids.items():
        text = text.replace(old, new)
    return text


def _last(options: Mapping[str, Option]) -> str | None:
    positions = [option.position for option in options.values() if option.position]
    return max(positions) if positions else None
