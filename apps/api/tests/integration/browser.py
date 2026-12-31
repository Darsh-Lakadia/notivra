"""A gateway on a real port, and a small stand-in for the editor in a browser."""

import asyncio
import contextlib
import uuid
from collections.abc import AsyncIterator, Callable
from typing import Any, Self

import uvicorn
from httpx import AsyncClient
from pycrdt import (
    Decoder,
    Doc,
    Text,
    XmlElement,
    XmlFragment,
    XmlText,
    create_awareness_message,
    create_sync_message,
    create_update_message,
    handle_sync_message,
    read_message,
    write_message,
    write_var_uint,
)
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed

from app.core.config import Settings
from app.core.csrf import SESSION_COOKIE
from app.realtime.main import create_app
from app.realtime.protocol import MessageType

ORIGIN = "http://test"


@contextlib.asynccontextmanager
async def running_gateway(settings: Settings) -> AsyncIterator[str]:
    """Yields its address. Stops it like a deployment would."""
    config = uvicorn.Config(create_app(settings), port=0, log_config=None, ws="websockets-sansio")
    server = uvicorn.Server(config)
    # Signal handlers belong to the test runner.
    server.capture_signals = contextlib.nullcontext  # type: ignore[method-assign,assignment]
    task = asyncio.create_task(server.serve())
    while not server.started:
        assert not task.done(), "The gateway did not start."
        await asyncio.sleep(0.01)
    port = server.servers[0].sockets[0].getsockname()[1]
    try:
        yield f"ws://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        await task


class Tab:
    """An open page. It follows the protocol the way the web app does."""

    def __init__(self, document: Doc[Any] | None = None) -> None:
        self.doc: Doc[Any] = document or Doc()
        self.title = self.doc.get("title", type=Text)
        self.content = self.doc.get("default", type=XmlFragment)
        self.access: str | None = None
        self.sent = 0
        self.acknowledged = 0
        self.awareness: list[bytes] = []
        self.close_code: int | None = None
        self.synced = False
        self.pongs = 0
        self._changed = asyncio.Event()
        self._socket: ClientConnection

    @classmethod
    @contextlib.asynccontextmanager
    async def open(
        cls,
        gateway: str,
        page: str | uuid.UUID,
        browser: AsyncClient | None,
        *,
        document: Doc[Any] | None = None,
        origin: str = ORIGIN,
    ) -> AsyncIterator[Self]:
        cookies = f"{SESSION_COOKIE}={browser.cookies[SESSION_COOKIE]}" if browser else ""
        tab = cls(document)
        async with connect(
            f"{gateway}/ws/doc/{page}",
            origin=origin,  # type: ignore[arg-type]
            additional_headers={"Cookie": cookies},
            max_size=None,
        ) as socket:
            tab._socket = socket
            listener = asyncio.create_task(tab._listen())
            try:
                yield tab
            finally:
                await socket.close()
                await listener

    async def _listen(self) -> None:
        try:
            await self._socket.send(create_sync_message(self.doc))
            async for message in self._socket:
                assert isinstance(message, bytes)
                await self._handle(message)
                self._notify()
        except ConnectionClosed:
            pass
        self.close_code = self._socket.close_code
        self._notify()

    async def _handle(self, message: bytes) -> None:
        match message[0]:
            case MessageType.SYNC:
                reply = handle_sync_message(message[1:], self.doc)
                if reply is not None:
                    # Contains everything this tab has and the server does not.
                    self.sent += 1
                    await self._socket.send(reply)
                else:
                    self.synced = True
            case MessageType.AWARENESS:
                self.awareness.append(read_message(message[1:]))
            case MessageType.ACK:
                self.acknowledged = Decoder(message[1:]).read_var_uint()
            case MessageType.ACCESS:
                self.access = read_message(message[1:]).decode()
            case MessageType.PING:
                self.pongs += 1

    def _notify(self) -> None:
        self._changed.set()

    async def until(self, condition: Callable[[Self], object]) -> None:
        async with asyncio.timeout(10):
            while not condition(self):
                self._changed.clear()
                await self._changed.wait()

    async def until_saved(self) -> None:
        await self.until(lambda tab: tab.synced and tab.acknowledged == tab.sent)

    async def send(self, message: bytes) -> None:
        await self._socket.send(message)

    async def edit(self, change: Callable[[Self], None]) -> None:
        before = self.doc.get_state()
        with self.doc.transaction():
            change(self)
        self.sent += 1
        await self.send(create_update_message(self.doc.get_update(before)))

    async def write_title(self, title: str) -> None:
        def change(tab: Self) -> None:
            tab.title.clear()
            tab.title.insert(0, title)

        await self.edit(change)

    async def add_paragraph(self, text: str) -> None:
        await self.edit(lambda tab: tab.append("paragraph", text))

    def append(self, node: str, text: str = "", **attributes: Any) -> None:
        element = XmlElement(node)
        self.content.children.append(element)
        for name, value in attributes.items():
            element.attributes[name] = value
        if text:
            content = XmlText()
            element.children.append(content)
            content.insert(0, text)

    async def show_presence(self, client_id: int, state: bytes) -> None:
        entry = write_var_uint(client_id) + write_var_uint(1) + write_message(state)
        await self.send(create_awareness_message(write_var_uint(1) + entry))

    @property
    def paragraphs(self) -> list[str]:
        return [
            "".join(str(text) for text in node.children)
            for node in self.content.children
            if isinstance(node, XmlElement) and node.tag == "paragraph"
        ]
