"""`/ws/events`: what changed in the user's workspaces, so that browsers load it again.

Each connection listens to the user's own channel and to one channel per workspace they are in.
Events hold IDs only. Browsers load what they may see through the API, which checks access.
"""

import asyncio
import contextlib
import time

import structlog
from fastapi import WebSocket, WebSocketDisconnect
from redis.asyncio import Redis
from redis.asyncio.client import PubSub
from redis.exceptions import RedisError
from sqlalchemy.exc import DBAPIError

from app.core.db import Database
from app.core.realtime import user_events_channel, workspace_events_channel
from app.core.security import Actor
from app.modules.sessions.service import SessionService
from app.modules.workspaces.service import WorkspaceAccess
from app.realtime.protocol import CloseCode

# How often the session and the list of workspaces are read again.
CHECK_SECONDS = 60
# Waking up now and then shows whether Valkey still answers.
LISTEN_SECONDS = 15

_DATABASE_ERRORS = (DBAPIError, OSError)

logger = structlog.stdlib.get_logger(__name__)


class _Ended(Exception):
    def __init__(self, code: int) -> None:
        self.code = code


class EventStream:
    def __init__(self, *, database: Database, valkey: Redis, subscriber: Redis) -> None:
        self._database = database
        self._valkey = valkey
        self._subscriber = subscriber

    async def serve(self, socket: WebSocket, token: str | None) -> int:
        """Returns the code to close the connection with."""
        if token is None:
            return CloseCode.UNAUTHENTICATED
        try:
            channels = await self._channels(token)
        except _Ended as ended:
            return ended.code
        pubsub = self._subscriber.pubsub()
        reader = asyncio.create_task(_wait_for_close(socket))
        try:
            await pubsub.subscribe(*channels)
            forwarder = asyncio.create_task(self._forward(socket, pubsub, token, channels))
            done, _ = await asyncio.wait({reader, forwarder}, return_when=asyncio.FIRST_COMPLETED)
            if forwarder not in done:
                # The browser left.
                forwarder.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await forwarder
                return CloseCode.RESTARTING
            try:
                forwarder.result()
            except _Ended as ended:
                return ended.code
            except WebSocketDisconnect:
                pass
            return CloseCode.RESTARTING
        except RedisError:
            logger.warning("events_unavailable", exc_info=True)
            return CloseCode.UNAVAILABLE
        finally:
            reader.cancel()
            with contextlib.suppress(asyncio.CancelledError, WebSocketDisconnect):
                await reader
            with contextlib.suppress(RedisError):
                await pubsub.aclose()

    async def _forward(
        self, socket: WebSocket, pubsub: PubSub, token: str, channels: set[str]
    ) -> None:
        checked_at = time.monotonic()
        while True:
            message = await pubsub.get_message(
                ignore_subscribe_messages=True, timeout=LISTEN_SECONDS
            )
            if message is not None and message["type"] == "message":
                data = message["data"]
                await socket.send_text(data.decode() if isinstance(data, bytes) else str(data))
            if time.monotonic() - checked_at > CHECK_SECONDS:
                checked_at = time.monotonic()
                wanted = await self._channels(token)
                if added := wanted - channels:
                    await pubsub.subscribe(*added)
                if removed := channels - wanted:
                    await pubsub.unsubscribe(*removed)
                channels = wanted

    async def _channels(self, token: str) -> set[str]:
        """Raises _Ended when the session is over."""
        try:
            async with self._database.unit_of_work() as session:
                actor: Actor | None = await SessionService(session, self._valkey).resolve(token)
                if actor is None:
                    raise _Ended(CloseCode.UNAUTHENTICATED)
                memberships = await WorkspaceAccess(session).memberships(actor)
        except _DATABASE_ERRORS:
            logger.warning("events_check_failed", exc_info=True)
            raise _Ended(CloseCode.UNAVAILABLE) from None
        return {user_events_channel(actor.user_id)} | {
            workspace_events_channel(member.workspace_id) for member in memberships
        }


async def _wait_for_close(socket: WebSocket) -> None:
    """Browsers send nothing on this connection. Anything they send is ignored."""
    while True:
        message = await socket.receive()
        if message["type"] == "websocket.disconnect":
            return
