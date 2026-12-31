"""Search: words in titles and content, suggestions, filters, backlinks and access."""

import uuid
from datetime import timedelta
from typing import Any

from httpx import AsyncClient
from sqlalchemy import update

from app.core.db import Database
from app.core.ids import new_id
from app.modules.pages.models import Page
from app.modules.search.service import SearchIndex
from tests.integration.test_documents import create_page, derive, write, write_lines

MARK, END = "\ue000", "\ue001"


async def search(person: AsyncClient, q: str, **params: Any) -> list[dict[str, Any]]:
    response = await person.get("/search", params={"q": q, **params})
    assert response.status_code == 200, response.text
    data: list[dict[str, Any]] = response.json()
    return data


async def titled(person: AsyncClient, workspace: str, title: str, **extra: Any) -> str:
    page = str(new_id())
    body = {"id": page, "workspace_id": workspace, "title": title, **extra}
    assert (await person.post("/pages", json=body)).status_code == 201
    return page


async def personal(person: AsyncClient) -> str:
    workspace: str = (await person.get("/workspaces")).json()["data"][0]["id"]
    return workspace


async def test_words_in_the_content_are_found_with_a_snippet(
    ada: AsyncClient, database: Database
) -> None:
    page = await create_page(ada)
    await write_lines(database, page, "Notes from Monday", "The quarterly budget review went well")
    await derive(database, page)

    found = await search(ada, "budg")

    assert [item["id"] for item in found] == [str(page)]
    assert f"{MARK}budget{END}" in found[0]["snippet"]
    assert await search(ada, "nothing-like-this") == []


async def test_a_title_is_found_before_the_page_has_content(ada: AsyncClient) -> None:
    page = await titled(ada, await personal(ada), "Holiday plans")

    found = await search(ada, "holi plan")

    assert [(item["id"], item["snippet"]) for item in found] == [(page, None)]
    # A new title is found at once.
    await ada.patch(f"/pages/{page}", json={"title": "Trip to Lisbon"})
    assert [item["id"] for item in await search(ada, "lisbon")] == [page]
    assert await search(ada, "holiday") == []


async def test_accents_and_case_do_not_matter(ada: AsyncClient) -> None:
    page = await titled(ada, await personal(ada), "Crème Brûlée recipe")

    assert [item["id"] for item in await search(ada, "creme BRULEE")] == [page]


async def test_pages_without_access_are_never_found(
    ada: AsyncClient, bob: AsyncClient, team: str, database: Database
) -> None:
    shared = await titled(ada, team, "Roadmap for everyone")
    private = await titled(ada, team, "Roadmap for the board")
    async with database.unit_of_work() as session:
        await session.execute(
            update(Page).where(Page.id == uuid.UUID(private)).values(inherit_permissions=False)
        )

    assert {item["id"] for item in await search(ada, "roadmap", workspace_id=team)} == {
        shared,
        private,
    }
    assert [item["id"] for item in await search(bob, "roadmap")] == [shared]
    assert await search(bob, "board") == []
    # Not even in suggestions.
    suggested = await bob.get("/search/suggest", params={"workspace_id": team, "q": "roadmap"})
    assert [item["id"] for item in suggested.json()] == [shared]


async def test_search_covers_every_workspace_or_one(ada: AsyncClient, team: str) -> None:
    mine = await titled(ada, await personal(ada), "Garden ideas")
    ours = await titled(ada, team, "Garden party")

    assert {item["id"] for item in await search(ada, "garden")} == {mine, ours}
    assert [item["id"] for item in await search(ada, "garden", workspace_id=team)] == [ours]
    assert (await search(ada, "garden", workspace_id=team))[0]["workspace_id"] == team


async def test_the_end_of_a_very_long_page_is_found(ada: AsyncClient, database: Database) -> None:
    page = await create_page(ada)
    # About 3 MB of text.
    words = ["filler"] * 430_000 + ["zebrafinch"]
    async with database.unit_of_work() as session:
        await SearchIndex(session).index(page, [" ".join(words)])

    found = await search(ada, "zebrafinch")

    assert [item["id"] for item in found] == [str(page)]
    assert f"{MARK}zebrafinch{END}" in found[0]["snippet"]


async def test_filters(ada: AsyncClient, database: Database) -> None:
    workspace = await personal(ada)
    page = await titled(ada, workspace, "Reading notes")
    table = await titled(ada, workspace, "Reading list", kind="database")
    old = await titled(ada, workspace, "Reading archive")
    await ada.post(f"/pages/{old}/archive")
    async with database.unit_of_work() as session:
        await session.execute(
            update(Page)
            .where(Page.id == uuid.UUID(page))
            .values(updated_at=Page.updated_at - timedelta(days=30))
        )
    me = (await ada.get("/users/me")).json()["id"]

    assert {item["id"] for item in await search(ada, "reading")} == {page, table}
    assert [item["id"] for item in await search(ada, "reading", kind="database")] == [table]
    assert [item["id"] for item in await search(ada, "reading", kind="page")] == [page]
    assert old in {item["id"] for item in await search(ada, "reading", include_archived=True)}
    recent = await search(ada, "reading", edited_after="2000-01-01T00:00:00Z", sort="edited")
    assert [item["id"] for item in recent] == [table, page]
    assert await search(ada, "reading", created_by=str(uuid.uuid4())) == []
    assert len(await search(ada, "reading", created_by=me)) == 2


async def test_suggestions_forgive_typos(ada: AsyncClient) -> None:
    workspace = await personal(ada)
    page = await titled(ada, workspace, "Marketing roadmap")

    for typed in ("marketng", "Roadmp", "market"):
        response = await ada.get("/search/suggest", params={"workspace_id": workspace, "q": typed})
        assert [item["id"] for item in response.json()] == [page], typed


async def test_backlinks(ada: AsyncClient, database: Database) -> None:
    target, linking, mentioning = [await create_page(ada) for _ in range(3)]
    await write(database, linking, lambda tab: tab.append("pageLink", id=str(target)))
    await derive(database, linking)
    await write(database, mentioning, lambda tab: tab.append("pageLink", id=str(target)))
    await derive(database, mentioning)

    response = await ada.get(f"/pages/{target}/backlinks")

    assert response.status_code == 200
    assert {item["id"] for item in response.json()} == {str(linking), str(mentioning)}
    await ada.delete(f"/pages/{mentioning}")
    assert [item["id"] for item in (await ada.get(f"/pages/{target}/backlinks")).json()] == [
        str(linking)
    ]


async def test_copies_are_found_too(ada: AsyncClient, database: Database) -> None:
    page = await create_page(ada)
    await write_lines(database, page, "Penguins live in the south")
    await derive(database, page)

    copy = (await ada.post(f"/pages/{page}/duplicate", json={})).json()["id"]

    assert {item["id"] for item in await search(ada, "penguins")} == {str(page), copy}
