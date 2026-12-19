"""Spike S1: a Yjs gateway that persists every update before acknowledging or broadcasting it.

Speaks the y-websocket protocol plus one extra message, ACK, which y-websocket clients can handle
by registering a handler. Built on pycrdt's document and message codecs. pycrdt-websocket's YRoom
is not used: it stores and broadcasts in unordered background tasks and never acknowledges.
"""

import asyncio
import contextlib
import logging
import os
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

import asyncpg
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from pycrdt import (
    Decoder,
    Doc,
    YMessageType,
    YSyncMessageType,
    create_awareness_message,
    create_sync_message,
    create_update_message,
    get_state,
    handle_sync_message,
    merge_updates,
    read_message,
    write_var_uint,
)
from redis.asyncio import Redis
from redis.exceptions import RedisError

ACK = 100
FLUSH_INTERVAL = float(os.environ.get("FLUSH_INTERVAL", "0.05"))
SEND_QUEUE_LIMIT = 1000
EMPTY_UPDATE = b"\x00\x00"

log = logging.getLogger("gateway")


@dataclass(eq=False)
class Client:
    socket: WebSocket
    queue: asyncio.Queue[bytes] = field(
        default_factory=lambda: asyncio.Queue(maxsize=SEND_QUEUE_LIMIT)
    )
    received: int = 0
    awareness_clocks: dict[int, int] = field(default_factory=dict)

    def send(self, message: bytes) -> None:
        try:
            self.queue.put_nowait(message)
        except asyncio.QueueFull:
            # Too slow to keep up. It reconnects and catches up with one state exchange.
            log.warning("dropping a slow client")
            self.writer.cancel()

    async def write_forever(self) -> None:
        while True:
            await self.socket.send_bytes(await self.queue.get())

    writer: asyncio.Task[None] = field(init=False)


@dataclass
class Batch:
    """Everything one room received during a flush interval."""

    room: Room
    updates: list[bytes]
    unacknowledged: dict[Client, int]
    awareness: dict[Client, tuple[int, bytes]]

    def __post_init__(self) -> None:
        self.update = merge_updates(*self.updates) if len(self.updates) > 1 else b"".join(self.updates)

    def deliver(self) -> list[bytes]:
        """Send to this instance's clients. Returns what other instances need."""
        remote = []
        if self.update:
            self.room.deliver_update(self.update)
            remote.append(b"U" + self.update)
        for client, count in self.unacknowledged.items():
            client.send(bytes([ACK]) + write_var_uint(count))
        if self.awareness:
            total = sum(count for count, _ in self.awareness.values())
            payload = write_var_uint(total) + b"".join(body for _, body in self.awareness.values())
            self.room.broadcast(create_awareness_message(payload))
            remote.append(b"A" + payload)
        return remote


class Room:
    def __init__(self, name: str, gateway: Gateway) -> None:
        self.name = name
        self.gateway = gateway
        self.doc: Doc = Doc()
        self.clients: set[Client] = set()
        self.updates: list[bytes] = []
        self.unacknowledged: dict[Client, int] = {}
        self.awareness: dict[Client, tuple[int, bytes]] = {}
        self.ready = asyncio.Event()

    async def load(self) -> None:
        rows = await self.gateway.pool.fetch(
            "SELECT data FROM document_updates WHERE doc = $1 ORDER BY id", self.name
        )
        if rows:
            self.doc.apply_update(merge_updates(*(row["data"] for row in rows)))
        self.ready.set()

    def handle(self, client: Client, message: bytes) -> None:
        kind = message[0]
        if kind == YMessageType.SYNC:
            if message[1] == YSyncMessageType.SYNC_STEP1:
                client.send(handle_sync_message(message[1:], self.doc))
                return
            payload = read_message(message[2:])
            client.received += 1
            if payload != EMPTY_UPDATE:
                get_state(payload)  # Raises on malformed input, before it reaches the database.
                self.updates.append(payload)
            self.unacknowledged[client] = client.received
            self.gateway.mark_dirty(self)
        elif kind == YMessageType.AWARENESS:
            payload = read_message(message[1:])
            self.awareness[client] = split_awareness(payload, client.awareness_clocks)
            self.gateway.mark_dirty(self)

    def take(self) -> Batch:
        batch = Batch(self, self.updates, self.unacknowledged, self.awareness)
        self.updates, self.unacknowledged, self.awareness = [], {}, {}
        return batch

    def deliver_update(self, update: bytes) -> None:
        self.doc.apply_update(update)
        self.broadcast(create_update_message(update))

    def deliver_remote(self, data: bytes) -> None:
        if data[:1] == b"U":
            self.deliver_update(data[1:])
        else:
            self.broadcast(create_awareness_message(data[1:]))

    def broadcast(self, message: bytes) -> None:
        for client in self.clients:
            client.send(message)

    def leave(self, client: Client) -> None:
        self.clients.discard(client)
        if client.awareness_clocks:
            # Tells the others at once, instead of after the protocol's 30 second timeout.
            entries = [
                write_var_uint(client_id) + write_var_uint(clock + 1) + write_var_uint(4) + b"null"
                for client_id, clock in client.awareness_clocks.items()
            ]
            self.awareness[client] = (len(entries), b"".join(entries))
            self.gateway.mark_dirty(self)


def split_awareness(payload: bytes, clocks: dict[int, int]) -> tuple[int, bytes]:
    """Return the number of entries and their bytes, and note the clock of each."""
    decoder = Decoder(payload)
    count = decoder.read_var_uint()
    body = payload[decoder.i0 :]
    for _ in range(count):
        client_id, clock = decoder.read_var_uint(), decoder.read_var_uint()
        decoder.read_message()
        clocks[client_id] = clock
    return count, body


class Gateway:
    pool: asyncpg.Pool

    def __init__(self) -> None:
        self.id = uuid.uuid4().bytes
        self.rooms: dict[str, Room] = {}
        self.dirty: set[Room] = set()
        self.wake = asyncio.Event()

    async def start(self) -> None:
        self.pool = await asyncpg.create_pool(os.environ["DATABASE_URL"], min_size=2, max_size=10)
        await self.pool.execute(
            """CREATE TABLE IF NOT EXISTS document_updates (
                id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                doc text NOT NULL,
                data bytea NOT NULL
            );
            CREATE INDEX IF NOT EXISTS document_updates_doc ON document_updates (doc, id)"""
        )
        self.valkey = Redis.from_url(os.environ["VALKEY_URL"])
        self.pubsub = self.valkey.pubsub(ignore_subscribe_messages=True)
        await self.pubsub.subscribe("gateway")  # listen() needs at least one subscription.
        self.tasks = [asyncio.create_task(self.listen()), asyncio.create_task(self.flush_forever())]

    def mark_dirty(self, room: Room) -> None:
        self.dirty.add(room)
        self.wake.set()

    async def flush_forever(self) -> None:
        """One loop for all rooms: one INSERT and one round trip to Valkey per interval, however
        many rooms are being edited."""
        while True:
            await self.wake.wait()
            await asyncio.sleep(FLUSH_INTERVAL)
            self.wake.clear()
            dirty, self.dirty = self.dirty, set()
            batches = [room.take() for room in dirty]
            await self.persist([(b.room.name, b.update) for b in batches if b.update])
            async with self.valkey.pipeline(transaction=False) as pipeline:
                for batch in batches:
                    for data in batch.deliver():
                        pipeline.publish(f"doc:{batch.room.name}", self.id + data)
                try:
                    await pipeline.execute()
                except RedisError:
                    # The updates are stored. Other instances miss them until they reload, which
                    # the production version has to repair by re-reading from the database.
                    log.exception("publish failed")

    async def persist(self, rows: list[tuple[str, bytes]]) -> None:
        if not rows:
            return
        delay = 0.1
        while True:
            try:
                await self.pool.execute(
                    "INSERT INTO document_updates (doc, data) "
                    "SELECT * FROM unnest($1::text[], $2::bytea[])",
                    [name for name, _ in rows],
                    [update for _, update in rows],
                )
                return
            except (asyncpg.PostgresError, asyncpg.InterfaceError, OSError):
                # Nothing is acknowledged meanwhile, so clients keep showing "saving".
                log.exception("persist failed, retrying")
                await asyncio.sleep(delay)
                delay = min(delay * 2, 5)

    async def listen(self) -> None:
        async for message in self.pubsub.listen():
            sender, data = message["data"][:16], message["data"][16:]
            room = self.rooms.get(message["channel"].decode().removeprefix("doc:"))
            if room is not None and sender != self.id:
                await room.ready.wait()
                room.deliver_remote(data)

    async def room(self, name: str) -> Room:
        if name not in self.rooms:
            room = self.rooms[name] = Room(name, self)
            # Subscribe first: an update stored after the load also arrives as a message.
            await self.pubsub.subscribe(f"doc:{name}")
            await room.load()
        room = self.rooms[name]
        await room.ready.wait()
        return room


gateway = Gateway()


@contextlib.asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    await gateway.start()
    yield


app = FastAPI(lifespan=lifespan)


@app.get("/healthz")
async def healthz() -> dict[str, int]:
    return {"rooms": len(gateway.rooms), "clients": sum(len(r.clients) for r in gateway.rooms.values())}


@app.websocket("/ws/doc/{name}")
async def document(socket: WebSocket, name: str) -> None:
    await socket.accept()
    room = await gateway.room(name)
    client = Client(socket)
    client.writer = asyncio.create_task(client.write_forever())
    room.clients.add(client)
    client.send(create_sync_message(room.doc))

    async def read_forever() -> None:
        while True:
            room.handle(client, await socket.receive_bytes())

    reader = asyncio.create_task(read_forever())
    try:
        done, pending = await asyncio.wait(
            {reader, client.writer}, return_when=asyncio.FIRST_COMPLETED
        )
        for task in pending:
            task.cancel()
        for task in done:
            if not task.cancelled() and (error := task.exception()):
                if not isinstance(error, WebSocketDisconnect | RuntimeError):
                    log.error("connection failed", exc_info=error)
    finally:
        room.leave(client)
