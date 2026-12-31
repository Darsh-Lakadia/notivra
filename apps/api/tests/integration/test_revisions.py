"""The history of pages: automatic and named versions, and bringing one back."""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select, update

from app.core.config import Settings
from app.core.db import Database
from app.core.ids import new_id
from app.modules.documents.models import Revision
from app.modules.documents.service import DocumentService
from tests.integration.browser import Tab, running_gateway
from tests.integration.conftest import SignIn
from tests.integration.test_documents import create_page, derive, read_lines, write_lines


@pytest.fixture
async def gateway(settings: Settings, database: Database) -> AsyncIterator[str]:  # noqa: ARG001
    async with running_gateway(settings) as address:
        yield address


async def revisions(person: AsyncClient, page: uuid.UUID) -> list[dict[str, object]]:
    response = await person.get(f"/pages/{page}/revisions")
    assert response.status_code == 200, response.text
    data: list[dict[str, object]] = response.json()["data"]
    return data


async def age(database: Database, page: uuid.UUID, by: timedelta) -> None:
    async with database.unit_of_work() as session:
        await session.execute(
            update(Revision)
            .where(Revision.page_id == page)
            .values(created_at=Revision.created_at - by)
        )


async def test_versions_are_kept_while_people_write(ada: AsyncClient, database: Database) -> None:
    page = await create_page(ada)
    await write_lines(database, page, "One")
    await derive(database, page)
    await write_lines(database, page, "Two")
    await derive(database, page)
    # Not again so soon.
    assert len(await revisions(ada, page)) == 1

    await age(database, page, timedelta(minutes=11))
    await derive(database, page)
    await derive(database, page)
    found = await revisions(ada, page)
    assert len(found) == 2
    assert found[0]["author"] is not None
    assert found[0]["name"] is None

    await age(database, page, timedelta(minutes=11))
    # Nothing changed since the last one.
    await derive(database, page)
    assert len(await revisions(ada, page)) == 2


async def test_a_named_version_can_be_brought_back(ada: AsyncClient, database: Database) -> None:
    page = await create_page(ada)
    await write_lines(database, page, "Draft")
    saved = await ada.post(f"/pages/{page}/revisions", json={"name": "  First draft "})
    assert saved.status_code == 201
    assert saved.json()["name"] == "First draft"
    await write_lines(database, page, "More")

    now = (await ada.get(f"/pages/{page}/content")).json()["content"]
    assert [node["content"][0]["text"] for node in now["content"]] == ["Draft", "More"]

    shown = (await ada.get(f"/revisions/{saved.json()['id']}")).json()
    assert [node["content"][0]["text"] for node in shown["content"]["content"]] == ["Draft"]

    assert (await ada.post(f"/revisions/{saved.json()['id']}/restore")).status_code == 204
    assert await read_lines(database, page) == ["Draft"]
    # What it had before can be brought back as well.
    latest = (await revisions(ada, page))[0]
    assert latest["name"] is None
    assert [
        node["content"][0]["text"]
        for node in (await ada.get(f"/revisions/{latest['id']}")).json()["content"]["content"]
    ] == ["Draft", "More"]


async def test_restoring_while_somebody_writes(
    gateway: str, ada: AsyncClient, bob: AsyncClient, team: str, database: Database
) -> None:
    page = new_id()
    body = {"id": str(page), "workspace_id": team}
    assert (await ada.post("/pages", json=body)).status_code == 201
    await write_lines(database, page, "Old")
    revision = (await ada.post(f"/pages/{page}/revisions", json={"name": "Old"})).json()["id"]

    async with Tab.open(gateway, page, bob) as tab:
        await tab.add_paragraph("Bob's line")
        await tab.until_saved()
        assert (await ada.post(f"/revisions/{revision}/restore")).status_code == 204
        await tab.add_paragraph("After")
        await tab.until_saved()
        await tab.until(lambda tab: tab.paragraphs == ["Old", "After"])

    assert await read_lines(database, page) == ["Old", "After"]


async def test_old_versions_are_thinned_out(ada: AsyncClient, database: Database) -> None:
    page = await create_page(ada)
    await write_lines(database, page, "Text")
    now = datetime.now(UTC)
    # Revisions are grouped by the hour and the day on the clock, so these are picked to be in one
    # hour, and in one day, whenever the test runs.
    hour = (now - timedelta(hours=30)).replace(minute=0, second=0, microsecond=0)
    day = (now - timedelta(days=10)).replace(hour=0, minute=0, second=0, microsecond=0)
    async with database.unit_of_work() as session:
        documents = DocumentService(session)
        for created_at in (
            now - timedelta(hours=1),
            now - timedelta(hours=2),
            hour + timedelta(minutes=30),
            hour + timedelta(minutes=20),
            hour + timedelta(minutes=10),
            day + timedelta(hours=12),
            day + timedelta(hours=11),
            now - timedelta(days=40),
        ):
            revision = await documents.save_revision(page, name=None, created_by=None)
            assert revision is not None
            revision.created_at = created_at
        named = await documents.save_revision(page, name="Keep", created_by=None)
        assert named is not None
        named.created_at = now - timedelta(days=400)

    async with database.unit_of_work() as session:
        await DocumentService(session).thin_revisions()
        left = sorted(
            await session.scalars(select(Revision.created_at).where(Revision.page_id == page))
        )

    # All of the last day, the latest of the hour, the latest of the day, and the named one.
    assert left == sorted(
        [
            now - timedelta(days=400),
            day + timedelta(hours=12),
            hour + timedelta(minutes=30),
            now - timedelta(hours=2),
            now - timedelta(hours=1),
        ]
    )


async def test_a_locked_page_is_not_restored(ada: AsyncClient, database: Database) -> None:
    page = await create_page(ada)
    await write_lines(database, page, "Text")
    revision = (await ada.post(f"/pages/{page}/revisions", json={"name": "V1"})).json()["id"]
    await ada.patch(f"/pages/{page}", json={"is_locked": True})

    refused = await ada.post(f"/revisions/{revision}/restore")

    assert (refused.status_code, refused.json()["code"]) == (409, "page_locked")


async def test_strangers_see_no_versions(
    ada: AsyncClient, sign_in: SignIn, database: Database
) -> None:
    page = await create_page(ada)
    await write_lines(database, page, "Secret")
    revision = (await ada.post(f"/pages/{page}/revisions", json={"name": "V1"})).json()["id"]
    eve = await sign_in("eve")

    assert (await eve.get(f"/revisions/{revision}")).status_code == 404
    assert (await eve.post(f"/revisions/{revision}/restore")).status_code == 404
    assert (await eve.get(f"/pages/{page}/revisions")).status_code == 404


async def test_a_page_nobody_opened_has_no_content(ada: AsyncClient) -> None:
    page = await create_page(ada)

    assert (await ada.get(f"/pages/{page}/content")).json() == {"content": None}
    assert await revisions(ada, page) == []
    refused = await ada.post(f"/pages/{page}/revisions", json={"name": "Empty"})
    assert (refused.status_code, refused.json()["code"]) == (409, "no_content")
