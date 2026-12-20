"""One open page and the people in it."""

import asyncio
import time
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

import structlog
from pycrdt import (
    Doc,
    YSyncMessageType,
    create_awareness_message,
    create_sync_message,
    create_update_message,
    handle_sync_message,
    merge_updates,
    read_message,
)
from starlette.websockets import WebSocket

from app.core.authz import AccessLevel, PageAction, page_allows
from app.core.realtime import AWARENESS, UPDATE
from app.modules.documents.content import EMPTY_UPDATE, load_document, read_title
from app.modules.documents.repository import StoredDocument
from app.realtime.protocol import (
    Awareness,
    MalformedMessage,
    MessageType,
    access_message,
    ack_message,
    farewell,
    join_awareness,
    split_awareness,
)

SEND_QUEUE_LIMIT = 1000

logger = structlog.stdlib.get_logger(__name__)


@dataclass(eq=False)
class Client:
    """One browser tab."""

    socket: WebSocket
    token: str
    user_id: uuid.UUID
    access: AccessLevel
    checked_at: float = field(default_factory=time.monotonic)
    queue: asyncio.Queue[bytes] = field(
        default_factory=lambda: asyncio.Queue(maxsize=SEND_QUEUE_LIMIT)
    )
    received: int = 0
    awareness_clocks: dict[int, int] = field(default_factory=dict)
    # Resolves to the close code.
    closed: asyncio.Future[int | None] = field(
        default_factory=lambda: asyncio.get_running_loop().create_future()
    )

    @property
    def can_edit(self) -> bool:
        return page_allows(self.access, PageAction.EDIT)

    def send(self, message: bytes) -> None:
        try:
            self.queue.put_nowait(message)
        except asyncio.QueueFull:
            # Too slow to keep up. It reconnects and catches up with one exchange.
            logger.warning("slow_client_dropped")
            self.close(None)

    def close(self, code: int | None) -> None:
        """Without a code, the browser connects again."""
        if not self.closed.done():
            self.closed.set_result(code)

    def set_access(self, access: AccessLevel) -> None:
        self.checked_at = time.monotonic()
        if access is not self.access:
            self.access = access
            self.send(access_message(access))

    async def write_forever(self) -> None:
        while True:
            await self.socket.send_bytes(await self.queue.get())


@dataclass(slots=True)
class Batch:
    """Everything that one room received between two writes."""

    room: Room
    updates: list[bytes]
    unacknowledged: dict[Client, int]
    awareness: dict[Client, Awareness]

    def merge(self) -> bytes | None:
        return merge_updates(*self.updates) if self.updates else None


class Room:
    def __init__(self, page_id: uuid.UUID, workspace_id: uuid.UUID, path: list[uuid.UUID]) -> None:
        self.page_id = page_id
        self.workspace_id = workspace_id
        self.path = path
        self.clients: set[Client] = set()
        # People who wait for the content. The room must not be closed meanwhile.
        self.entering = 0
        self.empty_since: float | None = None
        # Set once this gateway hears about edits that others store.
        self.subscribed = asyncio.Event()
        # Set when applying an edit failed halfway.
        self.broken = False
        # The title as the list of pages shows it.
        self.stored_title = ""
        self.last_editor: uuid.UUID | None = None
        # Since derived data was last brought up to date.
        self.first_edit_at: float | None = None
        self.last_edit_at = 0.0
        self.recorded_at = 0.0
        self._doc: Doc[Any] = Doc()
        self._updates: list[bytes] = []
        self._unacknowledged: dict[Client, int] = {}
        self._awareness: dict[Client, Awareness] = {}

    @property
    def title(self) -> str:
        return read_title(self._doc)

    def load(self, title: str, stored: StoredDocument) -> None:
        self.stored_title = title
        self._doc = load_document(stored.state, stored.updates)

    def catch_up(self, stored: StoredDocument) -> None:
        """Add what the database has and this room missed."""
        before = self._doc.get_state()
        self._doc.apply_update(merge_updates(stored.state, *stored.updates))
        missed = self._doc.get_update(before)
        if missed != EMPTY_UPDATE:
            self._broadcast(create_update_message(missed))

    def add(self, client: Client) -> None:
        self.clients.add(client)
        client.send(access_message(client.access))
        client.send(create_sync_message(self._doc))

    def remove(self, client: Client) -> bool:
        """Whether there is something to tell the others."""
        self.clients.discard(client)
        if client.awareness_clocks:
            self._awareness[client] = farewell(client.awareness_clocks)
        return bool(client.awareness_clocks)

    def close(self, code: int | None) -> None:
        for client in self.clients:
            client.close(code)

    def handle(self, client: Client, message: bytes) -> bool:
        """Whether there is something to store or to pass on."""
        try:
            return self._handle(client, message)
        # What pycrdt raises for input that it cannot read.
        except (IndexError, ValueError) as exc:
            raise MalformedMessage from exc
        except MalformedMessage:
            raise
        # An update can be readable and still not fit the document. Depending on where pycrdt
        # notices, it raises a RuntimeError or a PanicException, which is not an Exception.
        except BaseException as exc:
            self.broken = True
            raise MalformedMessage from exc

    def _handle(self, client: Client, message: bytes) -> bool:
        match message[0]:
            case MessageType.SYNC if message[1] == YSyncMessageType.SYNC_STEP1:
                reply = handle_sync_message(message[1:], self._doc)
                if reply is not None:
                    client.send(reply)
                return False
            case MessageType.SYNC:
                return self._receive_update(client, read_message(message[2:]))
            case MessageType.AWARENESS:
                payload = read_message(message[1:])
                self._awareness[client] = split_awareness(payload, client.awareness_clocks)
                return True
            case MessageType.PING:
                client.send(message)
                return False
            case _:
                raise MalformedMessage

    def _receive_update(self, client: Client, update: bytes) -> bool:
        if update != EMPTY_UPDATE:
            if not client.can_edit:
                # It is not acknowledged, so the browser knows that it was not saved.
                client.send(access_message(client.access))
                return False
            # Before it is stored. A broken one would keep everybody from opening the page.
            self._doc.apply_update(update)
            self._updates.append(update)
            self.last_editor = client.user_id
        client.received += 1
        self._unacknowledged[client] = client.received
        return True

    def take(self) -> Batch:
        batch = Batch(self, self._updates, self._unacknowledged, self._awareness)
        self._updates, self._unacknowledged, self._awareness = [], {}, {}
        return batch

    def deliver(self, batch: Batch, update: bytes | None) -> Iterator[bytes]:
        """Send to the people connected here. Yields what the other gateways need."""
        if update is not None:
            self.last_edit_at = time.monotonic()
            if self.first_edit_at is None:
                self.first_edit_at = self.last_edit_at
            self._broadcast(create_update_message(update))
            yield UPDATE + update
        for client, count in batch.unacknowledged.items():
            client.send(ack_message(count))
        if batch.awareness:
            awareness = join_awareness(batch.awareness.values())
            self._broadcast(create_awareness_message(awareness))
            yield AWARENESS + awareness

    def deliver_remote(self, data: bytes) -> None:
        """Pass on what another gateway, or the API, has stored."""
        kind, payload = data[:1], data[1:]
        if kind == UPDATE:
            self._doc.apply_update(payload)
            # Whoever stored it takes care of the list of pages too.
            self.stored_title = self.title
            self._broadcast(create_update_message(payload))
        elif kind == AWARENESS:
            self._broadcast(create_awareness_message(payload))

    def _broadcast(self, message: bytes) -> None:
        for client in self.clients:
            client.send(message)
