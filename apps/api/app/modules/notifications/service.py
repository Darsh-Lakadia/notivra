"""Creating notifications and telling the browsers of the people they are for."""

import uuid
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import PageParams
from app.core.realtime import Event, EventType, Realtime
from app.modules.notifications.models import Notification
from app.modules.notifications.repository import NotificationRepository

# A comment's words in a notification. The comment itself has them all.
EXCERPT_LENGTH = 200


class NotificationService:
    def __init__(self, session: AsyncSession, realtime: Realtime) -> None:
        self._session = session
        self._notifications = NotificationRepository(session)
        self._realtime = realtime

    def notify(
        self,
        user_ids: Iterable[uuid.UUID],
        *,
        type: str,  # noqa: A002
        workspace_id: uuid.UUID,
        page_id: uuid.UUID | None,
        actor_id: uuid.UUID | None,
        payload: dict[str, Any] | None = None,
    ) -> None:
        """Nobody is told about what they did themselves."""
        recipients = {user_id for user_id in user_ids if user_id != actor_id}
        if not recipients:
            return
        self._notifications.add_all(
            [
                Notification(
                    user_id=user_id,
                    workspace_id=workspace_id,
                    type=type,
                    page_id=page_id,
                    actor_id=actor_id,
                    payload=payload or {},
                )
                for user_id in recipients
            ]
        )
        self._realtime.notify_users(
            self._session,
            recipients,
            Event(type=EventType.NOTIFICATIONS, workspace_id=workspace_id, page_id=page_id),
        )

    async def list(
        self, user_id: uuid.UUID, workspace_id: uuid.UUID, params: PageParams, *, unread_only: bool
    ) -> tuple[list[Notification], str | None]:
        return await self._notifications.list_for(
            user_id, workspace_id, params, unread_only=unread_only
        )

    async def count_unread(self, user_id: uuid.UUID, workspace_id: uuid.UUID) -> int:
        return await self._notifications.count_unread(user_id, workspace_id)

    async def mark_read(
        self, user_id: uuid.UUID, workspace_id: uuid.UUID, notification_id: uuid.UUID | None
    ) -> None:
        if await self._notifications.mark_read(
            user_id, workspace_id, datetime.now(UTC), notification_id
        ):
            # The person's other tabs.
            self._realtime.notify_users(
                self._session,
                [user_id],
                Event(type=EventType.NOTIFICATIONS, workspace_id=workspace_id),
            )


def excerpt(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= EXCERPT_LENGTH else f"{text[: EXCERPT_LENGTH - 1]}…"
