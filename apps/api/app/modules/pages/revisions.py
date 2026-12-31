"""The content of a page for readers without Yjs, and its history."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import PageAction
from app.core.errors import Conflict, NotFound
from app.core.pagination import PageParams
from app.core.realtime import Realtime
from app.core.security import Actor
from app.modules.documents.models import Revision
from app.modules.documents.service import DocumentService
from app.modules.pages.models import MAX_TITLE
from app.modules.pages.repository import PageRepository
from app.modules.pages.service import PageAccess


class PageRevisions:
    def __init__(self, session: AsyncSession, *, realtime: Realtime) -> None:
        self._documents = DocumentService(session)
        self._access = PageAccess(session)
        self._pages = PageRepository(session)
        self._realtime = realtime

    async def read_current(self, actor: Actor, page_id: uuid.UUID) -> dict[str, Any] | None:
        await self._access.authorize(actor, page_id, PageAction.VIEW)
        return await self._documents.read(page_id)

    async def list(
        self, actor: Actor, page_id: uuid.UUID, params: PageParams
    ) -> tuple[list[Revision], str | None]:
        await self._access.authorize(actor, page_id, PageAction.VIEW)
        return await self._documents.list_revisions(page_id, params)

    async def save(self, actor: Actor, page_id: uuid.UUID, name: str) -> Revision:
        await self._access.authorize(actor, page_id, PageAction.EDIT)
        revision = await self._documents.save_revision(page_id, name=name, created_by=actor.user_id)
        if revision is None:
            raise Conflict("This page has no content yet.", code="no_content")
        return revision

    async def get(self, actor: Actor, revision_id: uuid.UUID) -> tuple[Revision, dict[str, Any]]:
        revision = await self._find(actor, revision_id, PageAction.VIEW)
        return revision, self._documents.read_revision(revision)

    async def restore(self, actor: Actor, revision_id: uuid.UUID) -> None:
        revision = await self._find(actor, revision_id, PageAction.EDIT)
        grant = await self._access.authorize(actor, revision.page_id, PageAction.EDIT)
        if grant.page.is_locked:
            raise Conflict("This page is locked. Unlock it first.", code="page_locked")
        title = await self._documents.restore(self._realtime, revision, restored_by=actor.user_id)
        if title is not None:
            await self._pages.record_edit(
                revision.page_id, title[:MAX_TITLE], actor.user_id, datetime.now(UTC)
            )

    async def _find(self, actor: Actor, revision_id: uuid.UUID, action: PageAction) -> Revision:
        revision = await self._documents.get_revision(revision_id)
        if revision is None:
            raise NotFound("This version does not exist.")
        # The same answer as above when the actor cannot see the page.
        try:
            await self._access.authorize(actor, revision.page_id, PageAction.VIEW)
        except NotFound as exc:
            raise NotFound("This version does not exist.") from exc
        if action is not PageAction.VIEW:
            await self._access.authorize(actor, revision.page_id, action)
        return revision
