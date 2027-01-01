"""Telling the realtime gateways about changes that happen outside of them.

Every gateway keeps open documents in memory, so it has to hear when another process changes one,
or changes who may use it. Messages can get lost while Valkey is down. The gateways make up for it:
they read documents again after a reconnect, and check access again every minute.
"""

import uuid
from collections.abc import Iterable
from enum import StrEnum

import structlog
from pydantic import BaseModel
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import after_commit

ACCESS_CHANNEL = "access"
DOCUMENT_CHANNEL_PREFIX = "doc:"
USER_EVENTS_PREFIX = "events:user:"
WORKSPACE_EVENTS_PREFIX = "events:workspace:"
SENDER_LENGTH = 16
# Marks messages that do not come from a gateway.
_API_SENDER = bytes(SENDER_LENGTH)

# What a message in a document's channel holds, after the sender.
UPDATE = b"U"
AWARENESS = b"A"
# The database has changes that were not announced one by one.
RELOAD = b"R"

logger = structlog.stdlib.get_logger(__name__)


def document_channel(page_id: uuid.UUID) -> str:
    return f"{DOCUMENT_CHANNEL_PREFIX}{page_id}"


def user_events_channel(user_id: uuid.UUID) -> str:
    return f"{USER_EVENTS_PREFIX}{user_id}"


def workspace_events_channel(workspace_id: uuid.UUID) -> str:
    return f"{WORKSPACE_EVENTS_PREFIX}{workspace_id}"


class EventType(StrEnum):
    # The user's notifications changed.
    NOTIFICATIONS = "notifications"
    # The comments of a page changed.
    COMMENTS = "comments"
    # Pages of the workspace were added, moved, renamed or removed.
    PAGES = "pages"


class Event(BaseModel):
    """What browsers hear on `/ws/events`. Only IDs: they load what they may see themselves."""

    type: EventType
    workspace_id: uuid.UUID
    page_id: uuid.UUID | None = None


class AccessChange(BaseModel):
    """Whose access to check again: everyone's who matches all the fields that are set."""

    workspace_id: uuid.UUID | None = None
    # Includes the pages below it.
    page_id: uuid.UUID | None = None
    user_id: uuid.UUID | None = None


class Realtime:
    """Messages are sent after the commit, so that nobody reads the old state because of them."""

    def __init__(self, valkey: Redis) -> None:
        self._valkey = valkey

    async def close(self) -> None:
        await self._valkey.aclose()

    def document_changed(self, session: AsyncSession, page_id: uuid.UUID, update: bytes) -> None:
        self._publish(session, document_channel(page_id), _API_SENDER + UPDATE + update)

    def access_changed(
        self,
        session: AsyncSession,
        *,
        workspace_id: uuid.UUID | None = None,
        page_id: uuid.UUID | None = None,
        user_id: uuid.UUID | None = None,
    ) -> None:
        change = AccessChange(workspace_id=workspace_id, page_id=page_id, user_id=user_id)
        self._publish(session, ACCESS_CHANNEL, change.model_dump_json(exclude_none=True).encode())

    def notify_users(
        self, session: AsyncSession, user_ids: Iterable[uuid.UUID], event: Event
    ) -> None:
        message = event.model_dump_json(exclude_none=True).encode()
        for user_id in set(user_ids):
            self._publish(session, user_events_channel(user_id), message)

    def notify_workspace(self, session: AsyncSession, event: Event) -> None:
        self._publish(
            session,
            workspace_events_channel(event.workspace_id),
            event.model_dump_json(exclude_none=True).encode(),
        )

    async def publish_now(self, channel: str, event: Event) -> None:
        """For processes that change nothing in the database first."""
        try:
            await self._valkey.publish(channel, event.model_dump_json(exclude_none=True).encode())
        except RedisError as exc:
            logger.warning("realtime_message_lost", channel=channel, error=repr(exc))

    def _publish(self, session: AsyncSession, channel: str, message: bytes) -> None:
        async def send() -> None:
            try:
                await self._valkey.publish(channel, message)
            except RedisError as exc:
                logger.warning("realtime_message_lost", channel=channel, error=repr(exc))

        after_commit(session, send)
