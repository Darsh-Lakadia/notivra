import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.pagination import PageParams, fetch_page
from app.modules.notifications.models import Notification


class NotificationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add_all(self, notifications: Sequence[Notification]) -> None:
        self._session.add_all(notifications)

    async def list_for(
        self, user_id: uuid.UUID, workspace_id: uuid.UUID, params: PageParams, *, unread_only: bool
    ) -> tuple[list[Notification], str | None]:
        query = (
            select(Notification)
            .where(Notification.user_id == user_id, Notification.workspace_id == workspace_id)
            .options(selectinload(Notification.actor))
        )
        if unread_only:
            query = query.where(Notification.read_at.is_(None))
        return await fetch_page(
            self._session,
            query,
            keys=[Notification.created_at, Notification.id],
            params=params,
            descending=True,
        )

    async def count_unread(self, user_id: uuid.UUID, workspace_id: uuid.UUID) -> int:
        count = await self._session.scalar(
            select(func.count()).where(
                Notification.user_id == user_id,
                Notification.workspace_id == workspace_id,
                Notification.read_at.is_(None),
            )
        )
        return count or 0

    async def mark_read(
        self,
        user_id: uuid.UUID,
        workspace_id: uuid.UUID,
        now: datetime,
        notification_id: uuid.UUID | None = None,
    ) -> int:
        """One of them, or all of the workspace. Returns how many were unread."""
        query = update(Notification).where(
            Notification.user_id == user_id,
            Notification.workspace_id == workspace_id,
            Notification.read_at.is_(None),
        )
        if notification_id is not None:
            query = query.where(Notification.id == notification_id)
        rows = await self._session.scalars(query.values(read_at=now).returning(Notification.id))
        return len(rows.all())
