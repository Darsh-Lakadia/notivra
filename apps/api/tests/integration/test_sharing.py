"""Sharing pages with people, restricting them, and links that anyone can open."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import update

from app.core.db import Database
from app.modules.pages.models import ShareLink
from tests.integration.conftest import SignIn
from tests.integration.test_documents import derive, write, write_lines
from tests.integration.test_files import upload
from tests.integration.test_pages import create


async def me(person: AsyncClient) -> str:
    user_id: str = (await person.get("/users/me")).json()["id"]
    return user_id


async def share(owner: AsyncClient, page: str, person: AsyncClient | None, level: str) -> Any:
    user_id = await me(person) if person else None
    response = await owner.put(
        f"/pages/{page}/permissions", json={"user_id": user_id, "access_level": level}
    )
    assert response.status_code == 200, response.text
    return response.json()


async def restrict(owner: AsyncClient, page: str, *, inherit: bool = False) -> None:
    response = await owner.put(f"/pages/{page}/inheritance", json={"inherit_permissions": inherit})
    assert response.status_code == 200, response.text


async def access(person: AsyncClient, page: str) -> str | None:
    response = await person.get(f"/pages/{page}")
    return response.json()["access"] if response.status_code == 200 else None


async def test_access_is_inherited_down_the_tree_until_a_page_restricts_it(
    ada: AsyncClient, bob: AsyncClient, team: str
) -> None:
    top = await create(ada, team, "Top")
    middle = await create(ada, team, "Middle", parent=top)
    bottom = await create(ada, team, "Bottom", parent=middle)
    assert await access(bob, bottom) == "can_edit"

    await restrict(ada, middle)

    assert await access(bob, top) == "can_edit"
    assert await access(bob, middle) is None
    assert await access(bob, bottom) is None
    # Shared on the restricted page, it reaches the pages below again.
    await share(ada, middle, bob, "can_comment")
    assert await access(bob, bottom) == "can_comment"
    # An override below gives more.
    await share(ada, bottom, bob, "full_access")
    assert await access(bob, bottom) == "full_access"
    assert await access(bob, middle) == "can_comment"

    sharing = (await bob.get(f"/pages/{bottom}/sharing")).json()
    assert sharing["restricted_by"]["id"] == middle
    entries = {entry["access_level"]: entry["inherited_from"] for entry in sharing["entries"]}
    assert entries == {"full_access": None}
    assert sharing["links"] == []


async def test_guests_see_only_what_is_shared_with_them(
    ada: AsyncClient, guest: AsyncClient, team: str
) -> None:
    page = await create(ada, team, "Plan")
    child = await create(ada, team, "Details", parent=page)
    assert await access(guest, page) is None

    # Sharing with every member does not include guests.
    await share(ada, page, None, "can_view")
    assert await access(guest, page) is None
    await share(ada, page, guest, "can_edit")
    assert await access(guest, child) == "can_edit"

    refused = await ada.put(
        f"/pages/{page}/permissions",
        json={"user_id": await me(guest), "access_level": "full_access"},
    )
    assert (refused.status_code, refused.json()["code"]) == (422, "guest_full_access")


async def test_pages_shared_below_what_a_person_can_open_are_listed_apart(
    ada: AsyncClient, guest: AsyncClient, team: str
) -> None:
    top = await create(ada, team, "Plan")
    inside = await create(ada, team, "Details", parent=top)
    deeper = await create(ada, team, "Budget", parent=inside)
    await share(ada, inside, guest, "can_view")
    await share(ada, deeper, guest, "can_edit")

    shared = (await guest.get(f"/workspaces/{team}/shared")).json()

    # The deeper page is in the tree, below the page shared with the guest.
    assert [page["id"] for page in shared] == [inside]
    assert shared[0]["has_children"] is True
    assert (await ada.get(f"/workspaces/{team}/shared")).json() == []


async def test_only_people_in_the_workspace_can_be_given_access(
    ada: AsyncClient, sign_in: SignIn, team: str
) -> None:
    page = await create(ada, team, "Plan")
    stranger = await sign_in("eve")

    response = await ada.put(
        f"/pages/{page}/permissions",
        json={"user_id": await me(stranger), "access_level": "can_view"},
    )

    assert (response.status_code, response.json()["code"]) == (422, "not_a_member")


async def test_removing_access(ada: AsyncClient, bob: AsyncClient, team: str) -> None:
    page = await create(ada, team, "Plan")
    await restrict(ada, page)
    bob_id = await me(bob)
    entries = (await share(ada, page, bob, "can_view"))["entries"]
    entry = next(entry for entry in entries if entry["user"] and entry["user"]["id"] == bob_id)
    assert await access(bob, page) == "can_view"

    assert (await ada.delete(f"/pages/{page}/permissions/{entry['id']}")).status_code == 204

    assert await access(bob, page) is None
    await restrict(ada, page, inherit=True)
    assert await access(bob, page) == "can_edit"


async def test_whoever_restricts_a_page_keeps_it(
    ada: AsyncClient, bob: AsyncClient, team: str
) -> None:
    # Full access for every member, so that Bob has no access of his own on the page.
    assert (
        await ada.patch(f"/workspaces/{team}", json={"member_default_access": "full_access"})
    ).status_code == 200
    page = await create(ada, team, "Plan")

    await restrict(bob, page)

    assert await access(bob, page) == "full_access"
    entries = (await bob.get(f"/pages/{page}/sharing")).json()["entries"]
    assert [entry["user"]["id"] for entry in entries] == [await me(bob)]


async def test_a_link_shows_the_page_and_its_subpages_without_an_account(
    ada: AsyncClient, client: AsyncClient, team: str, database: Database
) -> None:
    page = await create(ada, team, "Handbook")
    chapter = await create(ada, team, "Chapter", parent=page)
    private = await create(ada, team, "Salaries", parent=page)
    await restrict(ada, private)
    await write_lines(database, uuid.UUID(page), "Welcome")
    await write(database, uuid.UUID(page), lambda tab: tab.append("pageLink", id=chapter))
    await write(database, uuid.UUID(page), lambda tab: tab.append("pageLink", id=private))
    await derive(database, uuid.UUID(page))
    link = await ada.post(f"/pages/{page}/share-links", json={})
    assert link.status_code == 201
    token = link.json()["token"]

    shared = await client.get(f"/api/v1/share/{token}")

    assert shared.status_code == 200
    body = shared.json()
    assert body["page"]["title"] == "Handbook"
    assert body["content"]["content"][0]["content"][0]["text"] == "Welcome"
    assert [child["id"] for child in body["children"]] == [chapter]
    # Links to pages the link does not show get no title.
    assert [linked["id"] for linked in body["linked_pages"]] == [chapter]
    below = await client.get(f"/api/v1/share/{token}/pages/{chapter}")
    assert below.status_code == 200
    assert [item["id"] for item in below.json()["breadcrumbs"]] == [page]
    # A page that stops inheriting is never shown, even by its address.
    assert (await client.get(f"/api/v1/share/{token}/pages/{private}")).status_code == 404
    # Nor is a page elsewhere in the workspace.
    other = await create(ada, team, "Elsewhere")
    assert (await client.get(f"/api/v1/share/{token}/pages/{other}")).status_code == 404


async def test_a_link_without_subpages(ada: AsyncClient, client: AsyncClient, team: str) -> None:
    page = await create(ada, team, "Handbook")
    chapter = await create(ada, team, "Chapter", parent=page)
    token = (await ada.post(f"/pages/{page}/share-links", json={"include_subpages": False})).json()[
        "token"
    ]

    assert (await client.get(f"/api/v1/share/{token}")).json()["children"] == []
    assert (await client.get(f"/api/v1/share/{token}/pages/{chapter}")).status_code == 404


async def test_links_stop_working_when_revoked_or_expired(
    ada: AsyncClient, client: AsyncClient, team: str, database: Database
) -> None:
    page = await create(ada, team, "Handbook")
    first = (await ada.post(f"/pages/{page}/share-links", json={})).json()
    soon = datetime.now(UTC) + timedelta(hours=1)
    second = (
        await ada.post(f"/pages/{page}/share-links", json={"expires_at": soon.isoformat()})
    ).json()
    links = (await ada.get(f"/pages/{page}/sharing")).json()["links"]
    assert {link["id"] for link in links} == {first["id"], second["id"]}
    assert "token" not in links[0]

    assert (await ada.delete(f"/share-links/{first['id']}")).status_code == 204
    async with database.unit_of_work() as session:
        await session.execute(
            update(ShareLink).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )

    for token in (first["token"], second["token"]):
        assert (await client.get(f"/api/v1/share/{token}")).status_code == 404
    assert (await ada.get(f"/pages/{page}/sharing")).json()["links"] == []
    assert (await client.get("/api/v1/share/not-a-token")).status_code == 404


async def test_a_trashed_page_is_not_shown_by_its_link(
    ada: AsyncClient, client: AsyncClient, team: str
) -> None:
    page = await create(ada, team, "Handbook")
    token = (await ada.post(f"/pages/{page}/share-links", json={})).json()["token"]

    await ada.delete(f"/pages/{page}")

    assert (await client.get(f"/api/v1/share/{token}")).status_code == 404


@pytest.mark.usefixtures("storage")
async def test_files_of_shared_pages_only(
    ada: AsyncClient, client: AsyncClient, team: str, database: Database
) -> None:
    page = await create(ada, team, "Handbook")
    other = await create(ada, team, "Elsewhere")
    shown = await upload(ada, page)
    hidden = await upload(ada, other)
    await write(database, uuid.UUID(page), lambda tab: tab.append("image", fileId=shown))
    await write(database, uuid.UUID(other), lambda tab: tab.append("image", fileId=hidden))
    await derive(database, uuid.UUID(page))
    await derive(database, uuid.UUID(other))
    token = (await ada.post(f"/pages/{page}/share-links", json={})).json()["token"]

    assert (await client.get(f"/api/v1/share/{token}/files/{shown}")).status_code == 302
    assert (await client.get(f"/api/v1/share/{token}/files/{hidden}")).status_code == 404
