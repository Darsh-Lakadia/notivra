"""Storing the content of pages, and what is calculated from it."""

import asyncio
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from pycrdt import XmlElement
from sqlalchemy import func, select

from app.core.db import Database
from app.core.ids import new_id
from app.modules.documents import service
from app.modules.documents.content import load_document, to_prosemirror
from app.modules.documents.models import Document, DocumentReference, DocumentUpdate
from app.modules.documents.repository import DocumentRepository
from app.modules.documents.service import DocumentService
from app.modules.pages.documents import PageDocuments
from tests.integration.browser import Tab
from tests.integration.conftest import SignIn


@pytest.fixture
async def ada(sign_in: SignIn) -> AsyncClient:
    return await sign_in("ada")


async def create_page(ada: AsyncClient, parent: uuid.UUID | None = None) -> uuid.UUID:
    workspace = (await ada.get("/workspaces")).json()["data"][0]["id"]
    page = new_id()
    body = {"id": str(page), "workspace_id": workspace, "parent_id": parent and str(parent)}
    assert (await ada.post("/pages", json=body)).status_code == 201
    return page


async def write(database: Database, page: uuid.UUID, change: Callable[[Tab], None]) -> None:
    async with database.unit_of_work() as session:
        _, stored = await PageDocuments(session).open(page)
        tab = Tab(load_document(stored.state, stored.updates))
        before = tab.doc.get_state()
        change(tab)
        await DocumentService(session).append({page: tab.doc.get_update(before)})


async def write_lines(database: Database, page: uuid.UUID, *lines: str) -> None:
    for line in lines:
        await write(database, page, lambda tab, line=line: tab.append("paragraph", line))  # type: ignore[misc]


async def read_lines(database: Database, page: uuid.UUID) -> list[str]:
    async with database.unit_of_work() as session:
        stored = await DocumentService(session).load(page)
    assert stored is not None
    content = to_prosemirror(load_document(stored.state, stored.updates))["content"]
    return [node["content"][0]["text"] for node in content if "content" in node]


async def count_updates(database: Database, page: uuid.UUID) -> int:
    async with database.unit_of_work() as session:
        return (
            await session.scalar(select(func.count()).where(DocumentUpdate.page_id == page))
        ) or 0


async def derive(database: Database, page: uuid.UUID, *, compact: bool = False) -> None:
    async with database.unit_of_work() as session:
        await DocumentService(session).derive(page, compact=compact)


async def test_derives_a_snapshot_and_references(ada: AsyncClient, database: Database) -> None:
    page, target = await create_page(ada), new_id()
    await write_lines(database, page, "one")
    await write(database, page, lambda tab: tab.append("pageLink", id=str(target)))
    await derive(database, page)

    async def load() -> tuple[object, list[tuple[str, uuid.UUID]]]:
        async with database.unit_of_work() as session:
            document = await session.get_one(Document, page)
            rows = await session.execute(
                select(DocumentReference.target_type, DocumentReference.target_id).where(
                    DocumentReference.page_id == page
                )
            )
            return document.snapshot, [(kind, found) for kind, found in rows]

    snapshot, references = await load()
    assert snapshot == {
        "type": "doc",
        "content": [
            {"type": "paragraph", "content": [{"type": "text", "text": "one"}]},
            {"type": "pageLink", "attrs": {"id": str(target)}},
        ],
    }
    assert references == [("page", target)]
    # There are few edits, so they stay as they are.
    assert await count_updates(database, page) == 2

    def remove_link(tab: Tab) -> None:
        assert isinstance(tab.content.children[1], XmlElement)
        del tab.content.children[1]

    await write(database, page, remove_link)
    await derive(database, page)
    assert (await load())[1] == []


async def test_compacts_many_edits(
    ada: AsyncClient, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "COMPACT_ROWS", 3)
    page = await create_page(ada)
    await write_lines(database, page, "one", "two")
    await derive(database, page)
    assert await count_updates(database, page) == 2
    await write_lines(database, page, "three")
    await derive(database, page)
    assert await count_updates(database, page) == 0
    assert await read_lines(database, page) == ["one", "two", "three"]
    await write_lines(database, page, "four")
    assert await read_lines(database, page) == ["one", "two", "three", "four"]


async def test_edits_during_a_compaction_are_kept(ada: AsyncClient, database: Database) -> None:
    page = await create_page(ada)
    expected = [str(number) for number in range(40)]

    async def compact_again_and_again() -> None:
        while True:
            await derive(database, page, compact=True)

    await write_lines(database, page, expected[0])
    async with asyncio.TaskGroup() as tasks:
        compacting = [tasks.create_task(compact_again_and_again()) for _ in range(2)]
        for line in expected[1:]:
            await write_lines(database, page, line)
            # What somebody reads is never missing a line either.
            assert (await read_lines(database, page))[-1] == line
        for task in compacting:
            task.cancel()
    assert await read_lines(database, page) == expected


async def test_finds_pages_to_compact(ada: AsyncClient, database: Database) -> None:
    edited, untouched = await create_page(ada), await create_page(ada)
    await write_lines(database, edited, "one", "two")
    async with database.unit_of_work() as session:
        _ = await PageDocuments(session).open(untouched)
        documents = DocumentRepository(session)
        now = datetime.now(UTC)
        assert await documents.list_edited(now + timedelta(minutes=1)) == [edited]
        assert await documents.list_edited(now - timedelta(hours=1)) == []


async def test_duplicates_include_the_content(ada: AsyncClient, database: Database) -> None:
    page = await create_page(ada)
    child = await create_page(ada, parent=page)
    never_opened = await create_page(ada, parent=page)
    await write_lines(database, page, "old")
    await derive(database, page, compact=True)
    await write_lines(database, page, "new")
    await write_lines(database, child, "below")

    copy = uuid.UUID((await ada.post(f"/pages/{page}/duplicate", json={})).json()["id"])
    workspace = (await ada.get("/workspaces")).json()["data"][0]["id"]
    children = await ada.get(f"/workspaces/{workspace}/pages", params={"parent_id": str(copy)})
    [first, second] = [uuid.UUID(item["id"]) for item in children.json()["data"]]
    await write_lines(database, page, "only in the original")

    assert await read_lines(database, copy) == ["old", "new"]
    assert await read_lines(database, first) == ["below"]
    async with database.unit_of_work() as session:
        assert await DocumentService(session).load(second) is None
        assert await DocumentService(session).load(never_opened) is None


async def test_edits_of_deleted_pages_are_dropped(ada: AsyncClient, database: Database) -> None:
    page, gone = await create_page(ada), new_id()
    await write_lines(database, page, "one")
    async with database.unit_of_work() as session:
        assert await DocumentService(session).append({page: b"\0\0", gone: b"\0\0"}) == {page}
    await ada.delete(f"/pages/{page}")
    await ada.delete(f"/pages/{page}/permanent")
    assert await count_updates(database, page) == 0
    await derive(database, page)
