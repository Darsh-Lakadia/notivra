"""The content of pages, for the realtime gateway."""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import AccessLevel, PageAction
from app.core.errors import NotFound
from app.core.security import Actor
from app.modules.documents.repository import StoredDocument
from app.modules.documents.service import DocumentService
from app.modules.pages.models import MAX_TITLE
from app.modules.pages.repository import PageRepository
from app.modules.pages.service import PageAccess
from app.modules.search.service import SearchIndex


@dataclass(frozen=True, slots=True)
class DocumentGrant:
    access: AccessLevel
    workspace_id: uuid.UUID
    path: list[uuid.UUID]


@dataclass(frozen=True, slots=True)
class PageEdit:
    """What changed on a page because somebody edited its content."""

    page_id: uuid.UUID
    title: str
    edited_by: uuid.UUID | None


class PageDocuments:
    def __init__(self, session: AsyncSession) -> None:
        self._pages = PageRepository(session)
        self._search = SearchIndex(session)
        self._access = PageAccess(session)
        self._documents = DocumentService(session)

    async def authorize(self, actor: Actor, page_id: uuid.UUID) -> DocumentGrant:
        """Raises NotFound when the actor cannot see the page."""
        grant = await self._access.authorize(actor, page_id, PageAction.VIEW)
        page = grant.page
        # Pages in the trash and locked pages can be looked at, but not changed.
        can_change = page.deleted_at is None and not page.is_locked
        access = grant.access if can_change else AccessLevel.CAN_VIEW
        return DocumentGrant(access, page.workspace_id, page.path)

    async def open(self, page_id: uuid.UUID) -> tuple[str, StoredDocument]:
        """The title as the page has it, and the content. Creates the document if needed."""
        # Locks the page: renaming it at the same moment must not leave the old title behind.
        title = await self._pages.lock_title(page_id)
        if title is None:
            raise NotFound("This page does not exist.")
        stored = await self._documents.load(page_id)
        if stored is None:
            await self._documents.create(page_id, title)
            stored = await self._documents.load(page_id)
            assert stored is not None  # noqa: S101
        return title, stored

    async def record_edits(self, edits: Iterable[PageEdit]) -> None:
        now = datetime.now(UTC)
        for edit in sorted(edits, key=lambda edit: edit.page_id):
            await self._pages.record_edit(edit.page_id, edit.title[:MAX_TITLE], edit.edited_by, now)
            await self._search.set_title(edit.page_id, edit.title[:MAX_TITLE])
