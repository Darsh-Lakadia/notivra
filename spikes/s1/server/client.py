"""A minimal Python Yjs client for load and durability tests."""

import asyncio
import itertools
import json
import random
import time
from collections.abc import Callable

from pycrdt import (
    Array,
    Decoder,
    Doc,
    Text,
    YMessageType,
    create_awareness_message,
    create_sync_message,
    create_update_message,
    handle_sync_message,
    write_var_uint,
)
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, InvalidHandshake

ACK = 100


class Editor:
    """Types into a document. Every edit also appends a record to a shared array, so that other
    editors can tell when it was made and whether it arrived."""

    def __init__(self, url: str, name: int, on_record: Callable[[list[int]], None]) -> None:
        self.url = url
        self.name = name
        self.doc: Doc = Doc()
        self.text = self.doc.get("text", type=Text)
        self.records = self.doc.get("records", type=Array)
        self.on_record = on_record
        self.numbers = itertools.count()
        self.acknowledged: set[int] = set()
        self.ack_latencies: list[float] = []
        # Message number -> the edits it carries, and when it was sent (None for a resync).
        self._in_flight: dict[int, tuple[list[int], int | None]] = {}
        self._typed = 0
        self._sent = 0
        self._clock = 0
        self._socket = None
        self.synced = asyncio.Event()
        self.records.observe(self._observe)

    def _observe(self, event) -> None:
        for change in event.delta:
            for record in change.get("insert", []):
                self.on_record([int(value) for value in record])

    async def type_once(self) -> None:
        number = next(self.numbers)
        self._typed = number + 1
        before = self.doc.get_state()
        now = time.time_ns()
        with self.doc.transaction():
            self.text.insert(random.randint(0, len(self.text)), "x")
            self.records.append([self.name, number, now])
        # While disconnected the edit stays in the document and is sent by the next sync.
        if self._socket is None or not self.synced.is_set():
            return
        self._sent += 1
        self._in_flight[self._sent] = ([number], now)
        try:
            await self._socket.send(create_update_message(self.doc.get_update(before)))
            await self._socket.send(self._cursor())
        except ConnectionClosed:
            pass

    def _cursor(self) -> bytes:
        self._clock += 1
        state = json.dumps(
            {"user": {"name": f"user {self.name}", "color": "#3b5bdb"}, "cursor": self._clock}
        ).encode()
        return create_awareness_message(
            write_var_uint(1)
            + write_var_uint(self.name + 1)
            + write_var_uint(self._clock)
            + write_var_uint(len(state))
            + state
        )

    async def run(self) -> None:
        """Stay connected, reconnecting like y-websocket does."""
        while True:
            try:
                async with connect(self.url, max_size=None, compression=None) as socket:
                    await self._serve(socket)
            except (OSError, ConnectionClosed, InvalidHandshake, TimeoutError):
                pass
            self.synced.clear()
            self._socket = None
            await asyncio.sleep(random.uniform(0.1, 0.5))

    async def _serve(self, socket) -> None:
        self._socket = socket
        self._sent = 0
        self._in_flight.clear()
        await socket.send(create_sync_message(self.doc))
        async for message in socket:
            if message[0] == YMessageType.SYNC:
                reply = handle_sync_message(message[1:], self.doc)
                if reply is not None:
                    # Everything typed so far is in this reply, acknowledged as one message.
                    self._sent += 1
                    self._in_flight[self._sent] = (list(range(self._typed)), None)
                    await socket.send(reply)
                    self.synced.set()
            elif message[0] == ACK:
                self._acknowledge(Decoder(message[1:]).read_var_uint())

    def _acknowledge(self, count: int) -> None:
        now = time.time_ns()
        for sequence in [s for s in self._in_flight if s <= count]:
            numbers, sent_at = self._in_flight.pop(sequence)
            self.acknowledged.update(numbers)
            if sent_at is not None:
                self.ack_latencies.append((now - sent_at) / 1e6)
