"""The realtime gateway, over real connections."""

import asyncio
import os
import socket
import subprocess
import sys
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from typing import Any

import pytest
from httpx import AsyncClient
from pycrdt import create_update_message
from redis.asyncio import Redis
from sqlalchemy.exc import OperationalError
from websockets.exceptions import WebSocketException

from app.core.config import Settings
from app.core.db import Database
from app.core.ids import new_id
from app.modules.documents.content import load_document, to_prosemirror
from app.modules.documents.service import DocumentService
from app.realtime import gateway as gateway_module
from app.realtime.protocol import CloseCode, MessageType
from tests.conftest import REQUIRED_SETTINGS
from tests.integration.browser import Tab, running_gateway
from tests.integration.conftest import SignIn, join

# Readable for pycrdt, but it puts text into something that cannot hold any.
BROKEN_UPDATE = bytes.fromhex(
    "0104f6b396a4daebcc0b000401057469746c6502686907010764656661756c740301700700"
    "f6b396a4daebcc0b00060400f6b396a4feebcc0b03017400"
)


@pytest.fixture
async def gateway(settings: Settings, database: Database) -> AsyncIterator[str]:  # noqa: ARG001
    async with running_gateway(settings) as address:
        yield address


async def create_workspace(owner: AsyncClient) -> str:
    response = await owner.post("/workspaces", json={"name": "Team"})
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


async def create_page(
    person: AsyncClient, workspace: str, title: str = "", parent: str | None = None
) -> str:
    page = str(new_id())
    body = {"id": page, "workspace_id": workspace, "title": title, "parent_id": parent}
    response = await person.post("/pages", json=body)
    assert response.status_code == 201, response.text
    return page


@pytest.fixture
async def workspace(ada: AsyncClient) -> str:
    return await create_workspace(ada)


@pytest.fixture
async def page(ada: AsyncClient, workspace: str) -> str:
    return await create_page(ada, workspace, "Plan")


async def stored_paragraphs(database: Database, page: str) -> list[str]:
    async with database.unit_of_work() as session:
        stored = await DocumentService(session).load(uuid.UUID(page))
    assert stored is not None
    content = to_prosemirror(load_document(stored.state, stored.updates))["content"]
    return [node["content"][0]["text"] for node in content]


async def get_title(person: AsyncClient, page: str) -> str:
    return str((await person.get(f"/pages/{page}")).json()["title"])


async def eventually(check: Callable[[], Awaitable[bool]]) -> None:
    async with asyncio.timeout(5):
        while not await check():  # noqa: ASYNC110
            await asyncio.sleep(0.05)


# --- Editing ---


async def test_people_see_each_others_edits(
    gateway: str, ada: AsyncClient, sign_in: SignIn, workspace: str, page: str, database: Database
) -> None:
    ben = await sign_in("ben")
    await join(ada, workspace, ben, "member")
    async with Tab.open(gateway, page, ada) as first, Tab.open(gateway, page, ben) as second:
        await first.until_saved()
        await second.until_saved()
        assert str(first.title) == "Plan"
        assert first.access == "full_access"
        assert second.access == "can_edit"

        await asyncio.gather(first.add_paragraph("from Ada"), second.add_paragraph("from Ben"))
        await first.until(lambda tab: len(tab.paragraphs) == 2)
        await second.until(lambda tab: len(tab.paragraphs) == 2)
        assert first.paragraphs == second.paragraphs
        await first.until_saved()
        await second.until_saved()
        assert await stored_paragraphs(database, page) == first.paragraphs


async def test_edits_made_offline_are_merged(gateway: str, ada: AsyncClient, page: str) -> None:
    async with Tab.open(gateway, page, ada) as offline:
        await offline.add_paragraph("before")
        await offline.until_saved()
    offline.append("paragraph", "offline")

    async with Tab.open(gateway, page, ada) as online:
        await online.add_paragraph("meanwhile")
        await online.until_saved()
        async with Tab.open(gateway, page, ada, document=offline.doc) as back:
            await back.until_saved()
            await online.until(lambda tab: len(tab.paragraphs) == 3)
            assert back.paragraphs == online.paragraphs
            assert set(online.paragraphs) == {"before", "offline", "meanwhile"}


async def test_everybody_is_told_when_somebody_leaves(
    gateway: str, ada: AsyncClient, page: str
) -> None:
    async with Tab.open(gateway, page, ada) as staying:
        async with Tab.open(gateway, page, ada) as leaving:
            await leaving.show_presence(7, b'{"name":"Ada"}')
            await staying.until(lambda tab: any(b"Ada" in entry for entry in tab.awareness))
        await staying.until(lambda tab: any(b"null" in entry for entry in tab.awareness))


async def test_answers_pings(gateway: str, ada: AsyncClient, page: str) -> None:
    async with Tab.open(gateway, page, ada) as tab:
        await tab.send(bytes([MessageType.PING]))
        await tab.until(lambda tab: tab.pongs == 1)


# --- Titles ---


async def test_the_title_is_part_of_the_content(gateway: str, ada: AsyncClient, page: str) -> None:
    async with Tab.open(gateway, page, ada) as tab:
        await tab.until_saved()
        await tab.write_title("Better\nplan\x00")

        async def is_renamed() -> bool:
            return await get_title(ada, page) == "Better plan"

        await eventually(is_renamed)

        renamed = await ada.patch(f"/pages/{page}", json={"title": "From the sidebar"})
        assert renamed.status_code == 200
        await tab.until(lambda tab: str(tab.title) == "From the sidebar")

    details = (await ada.get(f"/pages/{page}")).json()
    assert details["title"] == "From the sidebar"
    assert details["editor"]["display_name"] == "Ada"

    copy = (await ada.post(f"/pages/{page}/duplicate", json={})).json()
    assert copy["title"] == "From the sidebar (copy)"
    async with Tab.open(gateway, copy["id"], ada) as tab:
        await tab.until(lambda tab: str(tab.title) == "From the sidebar (copy)")
    assert await get_title(ada, page) == "From the sidebar"


async def test_a_page_renamed_before_it_is_opened(
    gateway: str, ada: AsyncClient, page: str
) -> None:
    await ada.patch(f"/pages/{page}", json={"title": "Renamed"})
    async with Tab.open(gateway, page, ada) as tab:
        await tab.until_saved()
        assert str(tab.title) == "Renamed"


# --- Access ---


async def test_who_may_connect(gateway: str, ada: AsyncClient, sign_in: SignIn, page: str) -> None:
    stranger = await sign_in("eve")
    cases: list[tuple[CloseCode, Mapping[str, Any]]] = [
        (CloseCode.UNAUTHENTICATED, {"browser": None}),
        (CloseCode.NOT_FOUND, {"browser": stranger}),
        (CloseCode.WRONG_ORIGIN, {"browser": ada, "origin": "https://evil.example"}),
        (CloseCode.NOT_FOUND, {"browser": ada, "page": new_id()}),
    ]
    for code, options in cases:
        async with Tab.open(gateway, **{"page": page, **options}) as tab:
            await tab.until(lambda tab: tab.close_code is not None)
            assert tab.close_code == code
            assert str(tab.title) == ""


async def test_losing_access_takes_effect_at_once(
    gateway: str,
    ada: AsyncClient,
    sign_in: SignIn,
    workspace: str,
    page: str,
    database: Database,
) -> None:
    ben = await sign_in("ben")
    await join(ada, workspace, ben, "member")
    ben_id = (await ben.get("/users/me")).json()["id"]
    async with Tab.open(gateway, page, ben) as tab:
        await tab.add_paragraph("allowed")
        await tab.until_saved()

        await ada.patch(f"/workspaces/{workspace}", json={"member_default_access": "can_view"})
        await tab.until(lambda tab: tab.access == "can_view")
        await tab.add_paragraph("too late")
        # Still connected, and told again that this was not saved.
        await tab.until(lambda tab: tab.access == "can_view")
        await asyncio.sleep(0.2)
        assert tab.acknowledged == tab.sent - 1
        assert await stored_paragraphs(database, page) == ["allowed"]

        await ada.delete(f"/workspaces/{workspace}/members/{ben_id}")
        await tab.until(lambda tab: tab.close_code == CloseCode.NOT_FOUND)


async def test_a_locked_page_can_only_be_looked_at(
    gateway: str, ada: AsyncClient, page: str, database: Database
) -> None:
    async with Tab.open(gateway, page, ada) as tab:
        await tab.add_paragraph("before")
        await tab.until_saved()

        await ada.patch(f"/pages/{page}", json={"is_locked": True})
        await tab.until(lambda tab: tab.access == "can_view")
        await tab.add_paragraph("while locked")
        await asyncio.sleep(0.2)
        assert await stored_paragraphs(database, page) == ["before"]

        await ada.patch(f"/pages/{page}", json={"is_locked": False})
        await tab.until(lambda tab: tab.access == "full_access")


async def test_signing_out_ends_the_connection(gateway: str, ada: AsyncClient, page: str) -> None:
    async with Tab.open(gateway, page, ada) as tab:
        await tab.until_saved()
        assert (await ada.post("/auth/logout")).status_code == 204
        await tab.until(lambda tab: tab.close_code == CloseCode.UNAUTHENTICATED)


async def test_expired_sessions_are_noticed(
    gateway: str,
    ada: AsyncClient,
    page: str,
    valkey: Redis,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with Tab.open(gateway, page, ada) as tab:
        await tab.until_saved()
        # Nobody sends a message when time passes, or when the message got lost.
        for key in await valkey.keys("session:*"):
            await valkey.set(key, "revoked")
        monkeypatch.setattr(gateway_module, "ACCESS_CHECK_SECONDS", 0)
        await tab.until(lambda tab: tab.close_code == CloseCode.UNAUTHENTICATED)


async def test_deleted_pages(gateway: str, ada: AsyncClient, workspace: str, page: str) -> None:
    child = await create_page(ada, workspace, parent=page)
    async with Tab.open(gateway, child, ada) as tab:
        await tab.until(lambda tab: tab.access == "full_access")
        await ada.delete(f"/pages/{page}")
        await tab.until(lambda tab: tab.access == "can_view")
        await ada.post(f"/pages/{page}/restore")
        await tab.until(lambda tab: tab.access == "full_access")
        await ada.delete(f"/pages/{page}")
        await ada.delete(f"/pages/{page}/permanent")
        await tab.until(lambda tab: tab.close_code == CloseCode.NOT_FOUND)


# --- When something goes wrong ---


@pytest.mark.parametrize(
    "message", [b"\x00", b"\x63", b"\x00\x02\x05abc", create_update_message(BROKEN_UPDATE)]
)
async def test_broken_messages(gateway: str, ada: AsyncClient, page: str, message: bytes) -> None:
    async with Tab.open(gateway, page, ada) as tab:
        await tab.add_paragraph("fine")
        await tab.until_saved()
        async with Tab.open(gateway, page, ada) as broken:
            await broken.until_saved()
            await broken.send(message)
            await broken.until(lambda tab: tab.close_code == CloseCode.MALFORMED)
    async with Tab.open(gateway, page, ada) as tab:
        await tab.until_saved()
        assert tab.paragraphs == ["fine"]
        await tab.add_paragraph("still works")
        await tab.until_saved()


async def test_nothing_is_called_saved_while_the_database_is_down(
    gateway: str,
    ada: AsyncClient,
    page: str,
    database: Database,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    down = True
    append = DocumentService.append

    async def fail(self: DocumentService, updates: Mapping[uuid.UUID, bytes]) -> set[uuid.UUID]:
        if down:
            raise OperationalError("INSERT", {}, ConnectionError())
        return await append(self, updates)

    async with Tab.open(gateway, page, ada) as tab, Tab.open(gateway, page, ada) as other:
        await tab.until_saved()
        await other.until_saved()
        monkeypatch.setattr(DocumentService, "append", fail)
        await tab.add_paragraph("patience")
        await asyncio.sleep(0.5)
        assert tab.acknowledged < tab.sent
        assert other.paragraphs == []
        down = False
        await tab.until_saved()
        await other.until(lambda tab: tab.paragraphs == ["patience"])
        assert await stored_paragraphs(database, page) == ["patience"]


async def test_stopping_stores_what_arrived_last(
    settings: Settings,
    ada: AsyncClient,
    page: str,
    database: Database,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with running_gateway(settings) as gateway, Tab.open(gateway, page, ada) as tab:
        await tab.until_saved()
        # The regular write would come too late.
        monkeypatch.setattr(gateway_module, "FLUSH_SECONDS", 60)
        await tab.add_paragraph("last words")
        await asyncio.sleep(0.1)
        assert tab.acknowledged < tab.sent
    assert await stored_paragraphs(database, page) == ["last words"]


async def test_rooms_close_when_nobody_is_left(
    gateway: str, ada: AsyncClient, page: str, valkey: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(gateway_module, "UNLOAD_SECONDS", 0)
    async with Tab.open(gateway, page, ada) as tab:
        await tab.add_paragraph("kept")
        await tab.until_saved()
        assert await valkey.pubsub_channels("doc:*") == [f"doc:{page}"]

    async def is_closed() -> bool:
        return not await valkey.pubsub_channels("doc:*")

    await eventually(is_closed)
    async with Tab.open(gateway, page, ada) as tab:
        await tab.until_saved()
        assert tab.paragraphs == ["kept"]


# --- Several gateways ---


async def test_gateways_share_edits(
    gateway: str, settings: Settings, ada: AsyncClient, page: str
) -> None:
    async with (
        running_gateway(settings) as second_gateway,
        Tab.open(gateway, page, ada) as first,
        Tab.open(second_gateway, page, ada) as second,
    ):
        await first.until_saved()
        await second.until_saved()
        await first.add_paragraph("one")
        await second.until(lambda tab: tab.paragraphs == ["one"])
        await second.show_presence(9, b'{"name":"Ada"}')
        await first.until(lambda tab: any(b"Ada" in entry for entry in tab.awareness))


async def test_gateways_catch_up_after_losing_messages(
    gateway: str,
    settings: Settings,
    ada: AsyncClient,
    page: str,
    valkey: Redis,
    database: Database,
) -> None:
    async with (
        running_gateway(settings) as second_gateway,
        Tab.open(gateway, page, ada) as first,
        Tab.open(second_gateway, page, ada) as second,
    ):
        await first.until_saved()
        await second.until_saved()
        # An edit that nobody hears about.
        unheard = Tab(load_document(first.doc.get_update()))
        before = unheard.doc.get_state()
        unheard.append("paragraph", "unheard")
        async with database.unit_of_work() as session:
            await DocumentService(session).append({uuid.UUID(page): unheard.doc.get_update(before)})
        assert second.paragraphs == []

        await valkey.client_kill_filter(_type="pubsub")
        await first.until(lambda tab: tab.paragraphs == ["unheard"])
        await second.until(lambda tab: tab.paragraphs == ["unheard"])
        await first.add_paragraph("heard")
        await second.until(lambda tab: tab.paragraphs == ["unheard", "heard"])


async def test_no_acknowledged_edit_is_lost_when_the_process_is_killed(
    settings: Settings, ada: AsyncClient, page: str, database: Database
) -> None:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    environment = {
        **os.environ,
        "ENVIRONMENT": "test",
        "DATABASE_URL": str(settings.database_url),
        "VALKEY_URL": str(settings.valkey_url),
        **{name.upper(): value for name, value in REQUIRED_SETTINGS.items()},
    }
    command = [sys.executable, "-m", "uvicorn", "app.realtime.main:create_app", "--factory"]
    document = None
    written = 0
    for number in range(4):
        process = await asyncio.to_thread(
            subprocess.Popen, [*command, "--port", str(port)], env=environment
        )
        try:
            tab = await _type_until_killed(
                f"ws://127.0.0.1:{port}", page, ada, document, process, seconds=0.2 + number / 10
            )
        finally:
            process.kill()
            await asyncio.to_thread(process.wait)
        document = tab.doc
        written = len(tab.paragraphs)
        stored = await stored_paragraphs(database, page)
        # Every paragraph is one message, after the one that the connection starts with.
        not_acknowledged = tab.sent - tab.acknowledged
        assert len(stored) >= written - not_acknowledged
        assert stored == tab.paragraphs[: len(stored)]

    # The browser still has the rest, and sends it once.
    async with (
        running_gateway(settings) as gateway,
        Tab.open(gateway, page, ada, document=document) as tab,
    ):
        await tab.until_saved()
    assert await stored_paragraphs(database, page) == [f"line {n}" for n in range(written)]


async def _type_until_killed(
    gateway: str,
    page: str,
    browser: AsyncClient,
    document: Any,
    process: subprocess.Popen[bytes],
    seconds: float,
) -> Tab:
    async with asyncio.timeout(30):
        while True:
            try:
                async with Tab.open(gateway, page, browser, document=document) as tab:
                    await tab.until_saved()
                    end = time.monotonic() + seconds
                    while True:
                        if time.monotonic() > end and process.poll() is None:
                            process.kill()
                        await tab.add_paragraph(f"line {len(tab.paragraphs)}")
                        await asyncio.sleep(0.005)
            except WebSocketException:
                return tab
            except OSError:
                # Still starting.
                await asyncio.sleep(0.1)
