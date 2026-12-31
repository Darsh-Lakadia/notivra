"""Keeps the open documents of this process in step with the browsers, the database and the other
gateways (ADR-0005).

An edit is stored before it is acknowledged or shown to anybody else.
"""

import asyncio
import itertools
import os
import signal
import time
import uuid
from collections.abc import AsyncIterator, Coroutine, Iterable
from contextlib import asynccontextmanager
from typing import Any

import structlog
from pydantic import ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.exc import DBAPIError
from starlette.websockets import WebSocket, WebSocketDisconnect

from app.core.celery import QueueName
from app.core.db import Database
from app.core.errors import NotFound, Unauthenticated
from app.core.jobs import Jobs
from app.core.realtime import (
    ACCESS_CHANNEL,
    DOCUMENT_CHANNEL_PREFIX,
    RELOAD,
    SENDER_LENGTH,
    AccessChange,
    Event,
    EventType,
    Realtime,
    document_channel,
    workspace_events_channel,
)
from app.modules.documents.service import DERIVE_TASK, DocumentService
from app.modules.pages.documents import DocumentGrant, PageDocuments, PageEdit
from app.modules.sessions.service import SessionService
from app.realtime.protocol import CloseCode, MalformedMessage
from app.realtime.room import Client, Room

# How long edits are collected before they are written together.
FLUSH_SECONDS = 0.05
TICK_SECONDS = 1
SUBSCRIBE_TIMEOUT = 2
# How long a room stays open without anybody in it.
UNLOAD_SECONDS = 60
# Catches changes whose message got lost, and sessions that have expired.
ACCESS_CHECK_SECONDS = 60
MAX_PARALLEL_CHECKS = 5
# Derived data is updated when the typing pauses, or at the latest after this time.
DERIVE_PAUSE_SECONDS = 2
DERIVE_MAX_SECONDS = 30
# "Edited a moment ago" does not have to be exact.
RECORD_EDIT_SECONDS = 30
MAX_RETRY_SECONDS = 5

_DATABASE_ERRORS = (DBAPIError, OSError)

logger = structlog.stdlib.get_logger(__name__)


class Gateway:
    def __init__(self, *, database: Database, valkey: Redis, events: Redis, jobs: Jobs) -> None:
        """`events` is a connection of its own, because it only listens."""
        self._id = uuid.uuid4().bytes
        self._database = database
        self._valkey = valkey
        self._pubsub = events.pubsub()
        self._jobs = jobs
        self._rooms: dict[uuid.UUID, Room] = {}
        # Reading the content of a room. Everyone who enters waits for the same task.
        self._opening: dict[Room, asyncio.Task[None]] = {}
        self._dirty: set[Room] = set()
        self._wake = asyncio.Event()
        self._flushing = asyncio.Lock()
        # Their edits are stored, but the other gateways do not know yet.
        self._unannounced: set[Room] = set()
        self._checks = asyncio.Semaphore(MAX_PARALLEL_CHECKS)
        self._tasks: set[asyncio.Task[None]] = set()
        # For workspace events, such as new titles.
        self._events = Realtime(valkey)

    @asynccontextmanager
    async def running(self) -> AsyncIterator[None]:
        for loop in (self._flush_forever, self._listen_forever, self._tick_forever):
            self._start(loop())
        try:
            yield
        finally:
            for task in self._tasks:
                task.cancel()
            await asyncio.gather(*self._tasks, return_exceptions=True)
            # What arrived last. The browsers keep it too, but may not come back soon.
            await self._flush()
            for room in self._rooms.values():
                if room.first_edit_at is not None:
                    await self._derive(room)
            await self._pubsub.aclose()

    def _start(self, work: Coroutine[Any, Any, None]) -> asyncio.Task[None]:
        task = asyncio.create_task(work)
        self._tasks.add(task)
        task.add_done_callback(self._finish)
        return task

    def _finish(self, task: asyncio.Task[None]) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and (error := task.exception()):
            # A gateway that only half works would look fine and store nothing. Start over.
            logger.critical("gateway_failed", exc_info=error)
            os.kill(os.getpid(), signal.SIGTERM)

    # --- Browsers ---

    async def serve(self, socket: WebSocket, page_id: uuid.UUID, token: str | None) -> int:
        """Returns the code to close the connection with."""
        if token is None:
            return CloseCode.UNAUTHENTICATED
        try:
            user_id, grant = await self._authorize(token, page_id)
            room = await self._enter(page_id, grant)
        except Unauthenticated:
            return CloseCode.UNAUTHENTICATED
        except NotFound:
            return CloseCode.NOT_FOUND
        except _DATABASE_ERRORS:
            logger.warning("open_failed", exc_info=True)
            return CloseCode.UNAVAILABLE
        client = Client(socket, token, user_id, grant.access)
        room.add(client)
        room.entering -= 1
        reader = asyncio.create_task(self._read_forever(room, client))
        writer = asyncio.create_task(client.write_forever())
        try:
            waiting: set[asyncio.Future[Any]] = {reader, writer, client.closed}
            done, _ = await asyncio.wait(waiting, return_when=asyncio.FIRST_COMPLETED)
            if reader in done:
                # Raises what nobody expected.
                reader.result()
            code = client.closed.result() if client.closed.done() else None
            return code or CloseCode.RESTARTING
        finally:
            reader.cancel()
            writer.cancel()
            # The writer fails when the browser is gone.
            await asyncio.gather(reader, writer, return_exceptions=True)
            if room.remove(client):
                self._mark_dirty(room)
            self._note_if_empty(room)

    async def _read_forever(self, room: Room, client: Client) -> None:
        try:
            while True:
                if room.handle(client, await _receive(client.socket)):
                    self._mark_dirty(room)
        except WebSocketDisconnect:
            client.close(None)
        except MalformedMessage:
            logger.warning("malformed_message", page_id=str(room.page_id), exc_info=True)
            client.close(CloseCode.MALFORMED)
            if room.broken:
                # The others come back to a room that was read from the database again.
                room.close(None)
                await self._unload(room)

    async def _authorize(self, token: str, page_id: uuid.UUID) -> tuple[uuid.UUID, DocumentGrant]:
        async with self._database.unit_of_work() as session:
            actor = await SessionService(session, self._valkey).resolve(token)
            if actor is None:
                raise Unauthenticated
            return actor.user_id, await PageDocuments(session).authorize(actor, page_id)

    async def _check_again(self, room: Room, client: Client) -> None:
        async with self._checks:
            try:
                _, grant = await self._authorize(client.token, room.page_id)
            except Unauthenticated:
                client.close(CloseCode.UNAUTHENTICATED)
            except NotFound:
                client.close(CloseCode.NOT_FOUND)
            except _DATABASE_ERRORS:
                # Nothing can be stored either, and the next check comes soon.
                logger.warning("access_check_failed", exc_info=True)
            else:
                room.path = grant.path
                client.set_access(grant.access)

    # --- Rooms ---

    async def _enter(self, page_id: uuid.UUID, grant: DocumentGrant) -> Room:
        """The room with its content. The caller stays counted in `entering`."""
        room = self._rooms.get(page_id)
        if room is None:
            room = self._rooms[page_id] = Room(page_id, grant.workspace_id, grant.path)
            self._opening[room] = asyncio.create_task(self._open(room))
        room.entering += 1
        room.empty_since = None
        try:
            if room in self._opening:
                # Shielded, so that one person who leaves does not stop it for the others.
                await asyncio.shield(self._opening[room])
        except BaseException:
            room.entering -= 1
            self._note_if_empty(room)
            raise
        return room

    async def _open(self, room: Room) -> None:
        try:
            await self._subscribe(room)
            # Read afterwards: whatever is stored from now on also arrives as a message.
            try:
                async with asyncio.timeout(SUBSCRIBE_TIMEOUT):
                    await room.subscribed.wait()
            except TimeoutError:
                logger.warning("room_opened_without_messages")
            async with self._database.unit_of_work() as session:
                title, stored = await PageDocuments(session).open(room.page_id)
            room.load(title, stored)
        except (NotFound, *_DATABASE_ERRORS):
            await self._unload(room)
            raise
        finally:
            del self._opening[room]

    def _note_if_empty(self, room: Room) -> None:
        if not room.clients and not room.entering:
            room.empty_since = time.monotonic()

    async def _subscribe(self, room: Room) -> None:
        try:
            await self._pubsub.subscribe(document_channel(room.page_id))
        except RedisError as exc:
            logger.warning("subscribe_failed", error=repr(exc))

    async def _catch_up(self, room: Room) -> None:
        """After messages may have been lost."""
        try:
            async with self._database.unit_of_work() as session:
                stored = await DocumentService(session).load(room.page_id)
        except _DATABASE_ERRORS:
            logger.warning("catch_up_failed", exc_info=True)
            # Other gateways may know more than this one. Everyone starts over.
            room.close(None)
            await self._unload(room)
            return
        if stored is None:
            room.close(CloseCode.NOT_FOUND)
        else:
            room.catch_up(stored)

    async def _unload(self, room: Room) -> None:
        if self._rooms.get(room.page_id) is not room:
            return
        del self._rooms[room.page_id]
        self._unannounced.discard(room)
        try:
            await self._pubsub.unsubscribe(document_channel(room.page_id))
        except RedisError as exc:
            logger.warning("unsubscribe_failed", error=repr(exc))

    # --- Storing ---

    def _mark_dirty(self, room: Room) -> None:
        self._dirty.add(room)
        self._wake.set()

    async def _flush_forever(self) -> None:
        """One loop for all rooms: one insert and one round trip to Valkey each time, however many
        rooms are being edited."""
        while True:
            await self._wake.wait()
            await asyncio.sleep(FLUSH_SECONDS)
            self._wake.clear()
            # Shielded, so that stopping the process does not interrupt a write halfway.
            flush = asyncio.create_task(self._flush())
            await asyncio.shield(flush)

    async def _flush(self) -> None:
        async with self._flushing:
            dirty, self._dirty = self._dirty, set()
            batches = [room.take() for room in dirty]
            updates = {
                batch.room.page_id: merged
                for batch in batches
                if (merged := batch.merge()) is not None
            }
            existing = await self._store(updates)
            messages: list[tuple[Room, bytes]] = []
            for batch in batches:
                room = batch.room
                update = updates.get(room.page_id)
                if update is not None and room.page_id not in existing:
                    # The page was deleted for good.
                    room.close(CloseCode.NOT_FOUND)
                    continue
                messages += [(room, message) for message in room.deliver(batch, update)]
            await self._announce(messages)
            await self._record_edits(batch.room for batch in batches if batch.updates)

    async def _store(self, updates: dict[uuid.UUID, bytes]) -> set[uuid.UUID]:
        if not updates:
            return set()
        for attempt in itertools.count():
            try:
                async with self._database.unit_of_work() as session:
                    return await DocumentService(session).append(updates)
            except _DATABASE_ERRORS:
                # Nothing is acknowledged meanwhile, so the browsers keep showing "Saving".
                logger.exception("store_failed", attempt=attempt)
                await asyncio.sleep(min(0.1 * 2 ** min(attempt, 10), MAX_RETRY_SECONDS))
        raise AssertionError

    async def _announce(self, messages: list[tuple[Room, bytes]]) -> None:
        """Tell the other gateways."""
        if not messages:
            return
        try:
            async with self._valkey.pipeline(transaction=False) as pipeline:
                for room, message in messages:
                    pipeline.publish(document_channel(room.page_id), self._id + message)
                await pipeline.execute()
        except RedisError as exc:
            logger.warning("announce_failed", error=repr(exc))
            self._unannounced.update(room for room, _ in messages)

    async def _record_edits(self, rooms: Iterable[Room]) -> None:
        """Keep the title and the last edit up to date where lists of pages show them."""
        now = time.monotonic()
        due = {
            room: PageEdit(room.page_id, title, room.last_editor)
            for room in rooms
            if (title := room.title) != room.stored_title
            or now - room.recorded_at > RECORD_EDIT_SECONDS
        }
        if not due:
            return
        try:
            async with self._database.unit_of_work() as session:
                await PageDocuments(session).record_edits(due.values())
        except _DATABASE_ERRORS:
            logger.warning("record_edits_failed", exc_info=True)
            return
        renamed = {
            room.workspace_id for room, edit in due.items() if edit.title != room.stored_title
        }
        for room, edit in due.items():
            room.stored_title = edit.title
            room.recorded_at = now
        # The sidebars show the new titles.
        for workspace_id in renamed:
            await self._events.publish_now(
                workspace_events_channel(workspace_id),
                Event(type=EventType.PAGES, workspace_id=workspace_id),
            )

    async def _derive(self, room: Room) -> None:
        if await self._jobs.send(DERIVE_TASK, str(room.page_id), queue=QueueName.REALTIME):
            room.first_edit_at = None

    # --- Messages from other processes ---

    async def _listen_forever(self) -> None:
        while True:
            try:
                await self._pubsub.subscribe(ACCESS_CHANNEL)
                while True:
                    # Waking up now and then checks whether the connection still works.
                    message = await self._pubsub.get_message(timeout=15)
                    if message is not None:
                        self._handle_message(
                            message["type"], message["channel"].decode(), message["data"]
                        )
            except RedisError as exc:
                logger.warning("listen_failed", error=repr(exc))
                await asyncio.sleep(TICK_SECONDS)

    def _handle_message(self, kind: str, channel: str, data: bytes) -> None:
        if channel == ACCESS_CHANNEL:
            if kind == "message":
                self._handle_access_change(data)
            return
        room = self._rooms.get(uuid.UUID(channel.removeprefix(DOCUMENT_CHANNEL_PREFIX)))
        if room is None:
            return
        if kind == "subscribe":
            # It is confirmed again after the connection was lost.
            if room.subscribed.is_set() or room not in self._opening:
                self._start(self._catch_up(room))
            room.subscribed.set()
        elif kind == "message" and data[:SENDER_LENGTH] != self._id:
            body = data[SENDER_LENGTH:]
            if room in self._opening:
                # The content is being read right now, and may or may not include this.
                self._start(self._catch_up_when_open(room, self._opening[room]))
            elif body == RELOAD:
                self._start(self._catch_up(room))
            else:
                room.deliver_remote(body)

    async def _catch_up_when_open(self, room: Room, opening: asyncio.Task[None]) -> None:
        await asyncio.wait({opening})
        if opening.exception() is None:
            await self._catch_up(room)

    def _handle_access_change(self, data: bytes) -> None:
        try:
            change = AccessChange.model_validate_json(data)
        except ValidationError:
            logger.exception("invalid_access_message")
            return
        for room in self._rooms.values():
            if change.workspace_id not in (None, room.workspace_id):
                continue
            if change.page_id is not None and change.page_id not in room.path:
                continue
            for client in room.clients:
                if change.user_id in (None, client.user_id):
                    self._start(self._check_again(room, client))

    # --- Every second ---

    async def _tick_forever(self) -> None:
        while True:
            await asyncio.sleep(TICK_SECONDS)
            now = time.monotonic()
            rooms = [room for room in self._rooms.values() if room not in self._opening]
            for room in rooms:
                if not room.subscribed.is_set():
                    await self._subscribe(room)
                if room.first_edit_at is not None and (
                    now - room.last_edit_at > DERIVE_PAUSE_SECONDS
                    or now - room.first_edit_at > DERIVE_MAX_SECONDS
                ):
                    await self._derive(room)
                for client in room.clients:
                    if now - client.checked_at > ACCESS_CHECK_SECONDS:
                        client.checked_at = now
                        self._start(self._check_again(room, client))
                if room.empty_since is not None and now - room.empty_since > UNLOAD_SECONDS:
                    await self._unload(room)
            # Those that failed before, or were left behind by a process that stopped.
            await self._record_edits(room for room in rooms if room.title != room.stored_title)
            unannounced, self._unannounced = self._unannounced, set()
            await self._announce([(room, RELOAD) for room in unannounced])


async def _receive(socket: WebSocket) -> bytes:
    message = await socket.receive()
    if message["type"] == "websocket.disconnect":
        raise WebSocketDisconnect(message["code"])
    data: bytes | None = message.get("bytes")
    if not data:
        raise MalformedMessage
    return data
