"""The notifications of one person in one workspace."""

import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import PageAction, WorkspaceAction, page_allows
from app.core.pagination import PageParams
from app.core.realtime import Realtime
from app.core.security import Actor
from app.modules.notifications.models import Notification
from app.modules.notifications.service import NotificationService
from app.modules.pages.models import Page
from app.modules.pages.repository import PageRepository
from app.modules.pages.service import PageAccess
from app.modules.workspaces.service import WorkspaceAccess


@dataclass(frozen=True)
class InboxItem:
    notification: Notification
    # None when it is about no page.
    page: Page | None


class PageInbox:
    def __init__(self, session: AsyncSession, *, realtime: Realtime) -> None:
        self._notifications = NotificationService(session, realtime)
        self._pages = PageRepository(session)
        self._access = PageAccess(session)
        self._workspaces = WorkspaceAccess(session)

    async def list(
        self, actor: Actor, workspace_id: uuid.UUID, params: PageParams, *, unread_only: bool
    ) -> tuple[list[InboxItem], str | None]:
        """Notifications about pages the person cannot open any more are left out."""
        member = await self._workspaces.authorize(actor, workspace_id, WorkspaceAction.VIEW)
        found, cursor = await self._notifications.list(
            actor.user_id, workspace_id, params, unread_only=unread_only
        )
        ids = [item.page_id for item in found if item.page_id is not None]
        pages = {page.id: page for page in await self._pages.list_summaries(ids)}
        access = await self._access.resolve(member, list(pages.values()))
        items = []
        for notification in found:
            page = pages.get(notification.page_id) if notification.page_id else None
            if notification.page_id is not None and (
                page is None
                or page.deleted_at is not None
                or not page_allows(access[page.id], PageAction.VIEW)
            ):
                continue
            items.append(InboxItem(notification, page))
        return items, cursor

    async def count_unread(self, actor: Actor, workspace_id: uuid.UUID) -> int:
        await self._workspaces.authorize(actor, workspace_id, WorkspaceAction.VIEW)
        return await self._notifications.count_unread(actor.user_id, workspace_id)

    async def mark_read(
        self, actor: Actor, workspace_id: uuid.UUID, notification_id: uuid.UUID | None
    ) -> None:
        await self._workspaces.authorize(actor, workspace_id, WorkspaceAction.VIEW)
        await self._notifications.mark_read(actor.user_id, workspace_id, notification_id)
