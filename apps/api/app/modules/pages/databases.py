"""Databases on pages: who may read and change them. A database follows the access of its page,
and its rows follow the database."""

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import PageAction
from app.core.errors import Conflict, NotFound, ValidationFailed
from app.core.jobs import Jobs
from app.core.realtime import Realtime
from app.core.security import Actor
from app.modules.audit.service import AuditService
from app.modules.databases.models import Property
from app.modules.databases.schemas import (
    CreatePropertyRequest,
    CreateRowRequest,
    CreateViewRequest,
    DatabaseResponse,
    Group,
    GroupsRequest,
    PropertyResponse,
    QueryRequest,
    RelationConfig,
    RollupConfig,
    RowResponse,
    UpdatePropertyRequest,
    UpdateViewRequest,
    ViewResponse,
)
from app.modules.databases.service import DatabaseService
from app.modules.databases.types import config_of, parse_title, validate_config
from app.modules.pages.models import Page
from app.modules.pages.schemas import UpdatePageRequest
from app.modules.pages.service import PageAccess, PageGrant, PageService


def _not_found() -> NotFound:
    return NotFound("This database does not exist, or you do not have access to it.")


class PageDatabases:
    def __init__(
        self, session: AsyncSession, *, audit: AuditService, realtime: Realtime, jobs: Jobs
    ) -> None:
        self._databases = DatabaseService(session, jobs=jobs)
        self._access = PageAccess(session)
        self._pages = PageService(session, audit=audit, realtime=realtime)

    async def _database(
        self, actor: Actor, database_id: uuid.UUID, action: PageAction
    ) -> PageGrant:
        try:
            grant = await self._access.authorize(actor, database_id, action)
        except NotFound as exc:
            raise _not_found() from exc
        if grant.page.kind != "database":
            raise _not_found()
        if action is not PageAction.VIEW and grant.page.is_locked:
            raise Conflict("This database is locked. Unlock it first.", code="page_locked")
        return grant

    async def _row(self, actor: Actor, row_id: uuid.UUID, action: PageAction) -> PageGrant:
        grant = await self._access.authorize(actor, row_id, action)
        if grant.page.kind != "row":
            raise NotFound("This row does not exist.")
        return grant

    # --- Schema ---

    async def get(self, actor: Actor, database_id: uuid.UUID) -> DatabaseResponse:
        await self._database(actor, database_id, PageAction.VIEW)
        properties, views = await self._databases.describe(database_id)
        return DatabaseResponse(id=database_id, properties=properties, views=views)

    async def add_property(
        self, actor: Actor, database_id: uuid.UUID, body: CreatePropertyRequest
    ) -> PropertyResponse:
        grant = await self._database(actor, database_id, PageAction.EDIT)
        await self._check_links(
            actor, grant.page, body.type, body.config, two_way=body.paired_name is not None
        )
        return await self._databases.add_property(
            database_id, body, database_title=grant.page.title
        )

    async def update_property(
        self, actor: Actor, property_id: uuid.UUID, body: UpdatePropertyRequest
    ) -> PropertyResponse:
        item, grant = await self._property(actor, property_id)
        if body.type is not None or body.config is not None:
            await self._check_links(
                actor, grant.page, body.type or item.type, body.config or item.config, two_way=False
            )
        return await self._databases.update_property(item, body)

    async def delete_property(self, actor: Actor, property_id: uuid.UUID) -> None:
        item, _ = await self._property(actor, property_id)
        await self._databases.delete_property(item)

    async def _property(self, actor: Actor, property_id: uuid.UUID) -> tuple[Property, PageGrant]:
        item = await self._databases.get_property(property_id)
        if item is None:
            raise NotFound("This property does not exist.")
        try:
            grant = await self._database(actor, item.database_id, PageAction.EDIT)
        except NotFound as exc:
            raise NotFound("This property does not exist.") from exc
        return item, grant

    async def _check_links(
        self,
        actor: Actor,
        database: Page,
        property_type: str,
        config: dict[str, Any],
        *,
        two_way: bool,
    ) -> None:
        """A relation needs access to the other database, and a rollup a relation of this one."""
        if property_type == "relation":
            target = config_of(RelationConfig, validate_config("relation", config)).database_id
            action = PageAction.EDIT if two_way else PageAction.VIEW
            grant = await self._database(actor, target, action)
            if grant.page.workspace_id != database.workspace_id:
                raise ValidationFailed(
                    "Related databases must be in the same workspace.", code="invalid_config"
                )
            if two_way and target == database.id:
                raise ValidationFailed(
                    "A relation to the same database is one-way.", code="invalid_config"
                )
        if property_type == "rollup":
            rollup = config_of(RollupConfig, validate_config("rollup", config))
            relation = await self._databases.get_property(rollup.relation_property_id)
            if (
                relation is None
                or relation.database_id != database.id
                or relation.type != "relation"
            ):
                raise ValidationFailed(
                    "Choose a relation property of this database.", code="invalid_rollup"
                )
            await self._database(
                actor, config_of(RelationConfig, relation.config).database_id, PageAction.VIEW
            )

    # --- Views ---

    async def add_view(
        self, actor: Actor, database_id: uuid.UUID, body: CreateViewRequest
    ) -> ViewResponse:
        await self._database(actor, database_id, PageAction.EDIT)
        return await self._databases.add_view(database_id, body, actor.user_id)

    async def update_view(
        self, actor: Actor, view_id: uuid.UUID, body: UpdateViewRequest
    ) -> ViewResponse:
        view = await self._databases.get_view(view_id)
        if view is None:
            raise NotFound("This view does not exist.")
        await self._database(actor, view.database_id, PageAction.EDIT)
        return await self._databases.update_view(view, body)

    async def delete_view(self, actor: Actor, view_id: uuid.UUID) -> None:
        view = await self._databases.get_view(view_id)
        if view is None:
            raise NotFound("This view does not exist.")
        await self._database(actor, view.database_id, PageAction.EDIT)
        await self._databases.delete_view(view)

    # --- Rows ---

    async def query(
        self, actor: Actor, database_id: uuid.UUID, body: QueryRequest
    ) -> tuple[list[RowResponse], str | None]:
        grant = await self._database(actor, database_id, PageAction.VIEW)
        return await self._databases.query(grant.page.workspace_id, database_id, body)

    async def groups(
        self, actor: Actor, database_id: uuid.UUID, body: GroupsRequest
    ) -> list[Group]:
        grant = await self._database(actor, database_id, PageAction.VIEW)
        return await self._databases.groups(grant.page.workspace_id, database_id, body)

    async def add_row(
        self, actor: Actor, database_id: uuid.UUID, body: CreateRowRequest
    ) -> RowResponse:
        title_id = await self._title_property(database_id)
        values = dict(body.values)
        title = parse_title(values.pop(title_id, "")) if title_id else ""
        row, created = await self._pages.add_row(
            actor, database_id, body.id, title=title, after_id=body.after_id
        )
        if created and values:
            database = await self._database(actor, database_id, PageAction.EDIT)
            for property_id in values:
                item = await self._databases.get_property(property_id)
                if item is not None and item.database_id == database_id:
                    await self._check_relation(actor, item)
            changed = await self._databases.set_values(
                database_id=database_id,
                workspace_id=database.page.workspace_id,
                row_id=row.id,
                values=values,
                by=actor.user_id,
            )
            await self._databases.refresh(changed)
        elif created:
            await self._databases.refresh({database_id: {row.id}})
        return (await self._databases.get_rows(database_id, [row.id]))[0]

    async def get_row(self, actor: Actor, row_id: uuid.UUID) -> RowResponse:
        grant = await self._row(actor, row_id, PageAction.VIEW)
        assert grant.page.parent_id is not None  # noqa: S101
        return (await self._databases.get_rows(grant.page.parent_id, [row_id]))[0]

    async def set_value(
        self,
        actor: Actor,
        row_id: uuid.UUID,
        property_id: uuid.UUID,
        value: Any,
        expected_version: int | None,
    ) -> RowResponse:
        grant = await self._row(actor, row_id, PageAction.EDIT)
        database_id = grant.page.parent_id
        assert database_id is not None  # noqa: S101
        database = await self._database(actor, database_id, PageAction.EDIT)
        if grant.page.is_locked:
            raise Conflict("This row is locked. Unlock it first.", code="page_locked")
        item = await self._databases.get_property(property_id)
        if item is None or item.database_id != database_id:
            raise NotFound("This property does not exist.")
        if item.type == "title":
            title = parse_title(value)
            await self._pages.update(actor, row_id, UpdatePageRequest(title=title))
            await self._databases.refresh({database_id: {row_id}})
        else:
            await self._check_relation(actor, item)
            changed = await self._databases.set_values(
                database_id=database_id,
                workspace_id=database.page.workspace_id,
                row_id=row_id,
                values={property_id: value},
                by=actor.user_id,
                expected_version=expected_version,
            )
            await self._databases.refresh(changed)
        return (await self._databases.get_rows(database_id, [row_id]))[0]

    async def _check_relation(self, actor: Actor, item: Property) -> None:
        """Choosing related rows needs to see them, and changing the other side to edit it."""
        if item.type == "relation":
            config = config_of(RelationConfig, item.config)
            action = PageAction.EDIT if config.paired_property_id else PageAction.VIEW
            await self._database(actor, config.database_id, action)

    async def _title_property(self, database_id: uuid.UUID) -> uuid.UUID | None:
        properties, _ = await self._databases.describe(database_id)
        return next((item.id for item in properties if item.type == "title"), None)
