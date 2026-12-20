"""The page tree. Who may call what is in test_permissions.py."""

import asyncio
import random
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import event, insert, select, update

from app.core.authz import AccessLevel
from app.core.db import Database
from app.core.ids import new_id
from app.core.pagination import PageParams
from app.modules.pages.models import Page, PagePermission, PageVisit
from app.modules.pages.repository import PageRepository
from app.modules.pages.service import TRASH_RETENTION, PageAccess
from app.modules.users.models import User
from app.modules.workspaces.models import Workspace, WorkspaceMember
from app.modules.workspaces.repository import WorkspaceRepository
from tests.integration.conftest import SignIn, join


@pytest.fixture
async def ada(sign_in: SignIn) -> AsyncClient:
    return await sign_in("ada")


@pytest.fixture
async def team(ada: AsyncClient) -> str:
    workspace: str = (await ada.post("/workspaces", json={"name": "Team"})).json()["id"]
    return workspace


@pytest.fixture
async def bob(sign_in: SignIn, ada: AsyncClient, team: str) -> AsyncClient:
    """A member of the team."""
    bob = await sign_in("bob")
    await join(ada, team, bob, "member")
    return bob


@pytest.fixture
async def guest(sign_in: SignIn, ada: AsyncClient, team: str) -> AsyncClient:
    guest = await sign_in("guest")
    await join(ada, team, guest, "guest")
    return guest


async def create(
    browser: AsyncClient, workspace: str, title: str, parent: str | None = None
) -> str:
    page_id = str(new_id())
    body = {"id": page_id, "workspace_id": workspace, "parent_id": parent, "title": title}
    response = await browser.post("/pages", json=body)
    assert response.status_code == 201, response.text
    return page_id


async def titles(browser: AsyncClient, path: str, **params: str) -> list[str]:
    response = await browser.get(path, params=params)
    assert response.status_code == 200, response.text
    return [item["title"] for item in response.json()["data"]]


async def names(browser: AsyncClient, path: str, **params: str) -> list[str]:
    """For lists that come in one part."""
    return [item["title"] for item in (await browser.get(path, params=params)).json()]


async def tree(browser: AsyncClient, workspace: str, parent: str | None = None) -> list[Any]:
    """The whole tree as nested lists, such as ["A", ["A1", "A2"], "B"]."""
    params = {"parent_id": parent} if parent else {}
    result: list[Any] = []
    response = await browser.get(f"/workspaces/{workspace}/pages", params=params)
    for page in response.json()["data"]:
        result.append(page["title"])
        children = await tree(browser, workspace, page["id"])
        assert page["has_children"] == bool(children)
        if children:
            result.append(children)
    return result


async def move(
    browser: AsyncClient, page: str, parent: str | None, after: str | None = None
) -> int:
    body = {"parent_id": parent, "after_id": after}
    return (await browser.post(f"/pages/{page}/move", json=body)).status_code


async def share(
    database: Database, workspace: str, page: str, email: str | None, level: str
) -> None:
    """Sharing has no endpoint before Phase 9. Without an email, all members get access."""
    async with database.unit_of_work() as session:
        user_id = await session.scalar(select(User.id).where(User.email == email))
        session.add(
            PagePermission(
                workspace_id=uuid.UUID(workspace),
                page_id=uuid.UUID(page),
                user_id=user_id,
                access_level=level,
            )
        )


async def make_private(database: Database, page: str) -> None:
    async with database.unit_of_work() as session:
        await session.execute(
            update(Page).where(Page.id == uuid.UUID(page)).values(inherit_permissions=False)
        )


# --- Create, read, change ---


async def test_create_and_read(ada: AsyncClient, team: str) -> None:
    top = await create(ada, team, "Top")
    middle = await create(ada, team, "Middle", top)
    page = await create(ada, team, "Page", middle)

    body = (await ada.get(f"/pages/{page}")).json()

    assert [item["title"] for item in body["breadcrumbs"]] == ["Top", "Middle"]
    assert (body["title"], body["parent_id"], body["access"]) == ("Page", middle, "full_access")
    assert body["creator"]["display_name"] == "Ada"
    assert body["is_favorite"] is False
    assert await tree(ada, team) == ["Top", ["Middle", ["Page"]]]


async def test_repeating_a_create_request_returns_the_same_page(
    ada: AsyncClient, bob: AsyncClient, team: str
) -> None:
    body = {"id": str(new_id()), "workspace_id": team, "title": "Once"}

    first = await ada.post("/pages", json=body)
    second = await ada.post("/pages", json=body)
    stolen = await bob.post("/pages", json=body)

    assert (first.status_code, second.status_code) == (201, 201)
    assert first.json() == second.json()
    assert (stolen.status_code, stolen.json()["code"]) == (409, "id_taken")
    assert await tree(ada, team) == ["Once"]


async def test_change_title_and_icon(ada: AsyncClient, team: str) -> None:
    page = await create(ada, team, "Old")

    await ada.patch(f"/pages/{page}", json={"title": "New", "icon": "🌱"})
    await ada.patch(f"/pages/{page}", json={"title": "Newer"})
    body = (await ada.get(f"/pages/{page}")).json()
    assert (body["title"], body["icon"]) == ("Newer", "🌱")

    await ada.patch(f"/pages/{page}", json={"icon": None})
    assert (await ada.get(f"/pages/{page}")).json()["icon"] is None
    too_long = await ada.patch(f"/pages/{page}", json={"title": "x" * 2001})
    assert too_long.status_code == 422


async def test_breadcrumbs_need_the_same_queries_at_any_depth(
    ada: AsyncClient, team: str, app: FastAPI
) -> None:
    statements: list[str] = []
    engine = app.state.database.engine.sync_engine
    event.listen(engine, "before_cursor_execute", lambda *args: statements.append(args[2]))
    counts = []
    page = None
    for depth in range(1, 31):
        page = await create(ada, team, f"Level {depth}", page)
        if depth in (5, 30):
            statements.clear()
            body = (await ada.get(f"/pages/{page}")).json()
            assert len(body["breadcrumbs"]) == depth - 1
            counts.append(len(statements))

    assert counts[0] == counts[1]


# --- Moving ---


async def test_reorder_and_nest(ada: AsyncClient, team: str) -> None:
    a, b, c = [await create(ada, team, title) for title in "ABC"]

    assert await move(ada, c, None, None) == 200
    assert await tree(ada, team) == ["C", "A", "B"]
    assert await move(ada, c, None, a) == 200
    assert await tree(ada, team) == ["A", "C", "B"]
    assert await move(ada, b, a) == 200
    assert await move(ada, c, a, b) == 200
    assert await tree(ada, team) == ["A", ["B", "C"]]
    # Where it is already.
    assert await move(ada, c, a, c) == 200
    # The page it should follow is somewhere else by now, so it goes to the end.
    d = await create(ada, team, "D")
    assert await move(ada, b, a, d) == 200
    assert await tree(ada, team) == ["A", ["C", "B"], "D"]


async def test_move_to_the_end(ada: AsyncClient, team: str) -> None:
    a, b, c = [await create(ada, team, title) for title in "ABC"]

    assert (await ada.post(f"/pages/{a}/move", json={"parent_id": None})).status_code == 200
    assert await tree(ada, team) == ["B", "C", "A"]
    await create(ada, team, "Inside", c)
    for page in (a, b):
        response = await ada.post(f"/pages/{page}/move", json={"parent_id": c, "after_id": page})
        assert response.status_code == 200
    assert await tree(ada, team) == ["C", ["Inside", "A", "B"]]


async def test_move_targets(
    ada: AsyncClient, bob: AsyncClient, team: str, database: Database
) -> None:
    a = await create(ada, team, "Plans")
    b = await create(ada, team, "Plan B", a)
    await create(ada, team, "Below", b)
    private = await create(ada, team, "Private plan")
    await make_private(database, private)
    page = await create(ada, team, "Read only plan")
    await make_private(database, page)
    await share(database, team, page, "bob@example.com", "can_view")

    path = f"/pages/{b}/move-targets"
    assert set(await names(ada, path)) == {"Plans", "Private plan", "Read only plan"}
    assert await names(bob, path) == ["Plans"]
    assert await names(ada, path, q="private") == ["Private plan"]
    [inside] = (await ada.get(f"/pages/{private}/move-targets", params={"q": "below"})).json()
    assert [item["title"] for item in inside["breadcrumbs"]] == ["Plans", "Plan B"]


async def test_search_finds_only_what_the_person_can_see(
    ada: AsyncClient, bob: AsyncClient, team: str, database: Database
) -> None:
    a = await create(ada, team, "Plans")
    await create(ada, team, "Plan B", a)
    await create(ada, team, "Notes")
    private = await create(ada, team, "Private plan")
    await make_private(database, private)

    path = f"/workspaces/{team}/page-search"
    assert set(await names(ada, path, q="plan")) == {"Plans", "Plan B", "Private plan"}
    assert set(await names(bob, path, q="plan")) == {"Plans", "Plan B"}
    assert len(await names(bob, path)) == 3


async def test_moving_takes_everything_below_along(ada: AsyncClient, team: str) -> None:
    a = await create(ada, team, "A")
    b = await create(ada, team, "B", a)
    c = await create(ada, team, "C", b)
    d = await create(ada, team, "D")

    assert await move(ada, b, d) == 200

    assert await tree(ada, team) == ["A", "D", ["B", ["C"]]]
    crumbs = (await ada.get(f"/pages/{c}")).json()["breadcrumbs"]
    assert [item["title"] for item in crumbs] == ["D", "B"]
    assert await move(ada, b, None) == 200
    crumbs = (await ada.get(f"/pages/{c}")).json()["breadcrumbs"]
    assert [item["title"] for item in crumbs] == ["B"]


async def test_impossible_moves(ada: AsyncClient, team: str) -> None:
    a = await create(ada, team, "A")
    b = await create(ada, team, "B", a)
    other = (await ada.post("/workspaces", json={"name": "Other"})).json()["id"]
    elsewhere = await create(ada, other, "Elsewhere")

    for parent, code in ((a, "page_cycle"), (b, "page_cycle"), (elsewhere, "other_workspace")):
        body = {"parent_id": parent, "after_id": None}
        response = await ada.post(f"/pages/{a}/move", json=body)
        assert (response.status_code, response.json()["code"]) == (409, code)
    assert await tree(ada, team) == ["A", ["B"]]


async def test_simultaneous_moves_cannot_create_a_loop(ada: AsyncClient, team: str) -> None:
    for _ in range(5):
        a, b = await create(ada, team, "A"), await create(ada, team, "B")

        results = await asyncio.gather(move(ada, a, b), move(ada, b, a))

        assert sorted(results) == [200, 409]


async def test_simultaneous_changes_give_one_order(ada: AsyncClient, team: str) -> None:
    pages = [await create(ada, team, str(number)) for number in range(6)]

    results = await asyncio.gather(
        *(move(ada, page, None, pages[0]) for page in pages[1:]),
        *(create(ada, team, "new") for _ in range(3)),
    )

    assert set(results[:5]) == {200}
    order = await tree(ada, team)
    assert sorted(order) == sorted([*"012345", "new", "new", "new"])
    # Every page has its own position, so one can still be put between any two.
    assert await move(ada, pages[0], None, pages[3]) == 200


async def test_very_deep_trees(ada: AsyncClient, team: str, database: Database) -> None:
    """A thousand levels can be read, moved, deleted and restored."""
    ids = [new_id() for _ in range(1000)]
    rows = [
        {
            "id": page_id,
            "workspace_id": uuid.UUID(team),
            "parent_id": ids[depth - 1] if depth else None,
            "path": ids[: depth + 1],
            "position": "a0",
            "title": str(depth),
        }
        for depth, page_id in enumerate(ids)
    ]
    async with database.unit_of_work() as session:
        await session.execute(insert(Page), rows)
    bottom = f"/pages/{ids[-1]}"
    target = await create(ada, team, "Target")

    assert len((await ada.get(bottom)).json()["breadcrumbs"]) == 999
    assert await move(ada, str(ids[1]), target) == 200
    crumbs = (await ada.get(bottom)).json()["breadcrumbs"]
    assert [item["title"] for item in crumbs[:3]] == ["Target", "1", "2"]
    assert (await ada.delete(f"/pages/{target}")).status_code == 204
    assert (await ada.get(bottom)).json()["deleted_at"] is not None
    assert (await ada.post(f"/pages/{target}/restore")).status_code == 204
    assert (await ada.get(bottom)).json()["deleted_at"] is None
    await ada.delete(f"/pages/{target}")
    assert (await ada.delete(f"/pages/{target}/permanent")).status_code == 204
    assert (await ada.get(bottom)).status_code == 404
    assert await tree(ada, team) == ["0"]


# --- Trash and archive ---


async def test_trash_and_restore(ada: AsyncClient, team: str) -> None:
    a = await create(ada, team, "A")
    b = await create(ada, team, "B", a)
    c = await create(ada, team, "C", b)
    trash = f"/workspaces/{team}/trash"

    # C goes first and by itself, so it stays in the trash when A comes back.
    await ada.delete(f"/pages/{c}")
    await ada.delete(f"/pages/{a}")
    assert await tree(ada, team) == []
    assert await titles(ada, trash) == ["A", "C"]
    assert await titles(ada, trash, q="a") == ["A"]
    assert await titles(ada, trash, q="%") == []

    blocked = await ada.post(f"/pages/{c}/restore")
    assert (blocked.status_code, blocked.json()["code"]) == (409, "parent_in_trash")
    inside = await ada.post(f"/pages/{b}/restore")
    assert (inside.status_code, inside.json()["code"]) == (409, "parent_in_trash")
    assert (await ada.post(f"/pages/{a}/restore")).status_code == 204
    assert await tree(ada, team) == ["A", ["B"]]
    assert (await ada.post(f"/pages/{c}/restore")).status_code == 204
    assert await tree(ada, team) == ["A", ["B", ["C"]]]


async def test_pages_in_the_trash_can_be_read_but_not_changed(ada: AsyncClient, team: str) -> None:
    page = await create(ada, team, "Page")
    other = await create(ada, team, "Other")
    await ada.delete(f"/pages/{page}")

    assert (await ada.get(f"/pages/{page}")).json()["deleted_at"] is not None
    attempts: list[tuple[str, str, dict[str, Any]]] = [
        ("PATCH", f"/pages/{page}", {"title": "x"}),
        ("POST", f"/pages/{page}/move", {"parent_id": other, "after_id": None}),
        ("POST", f"/pages/{other}/move", {"parent_id": page, "after_id": None}),
        ("POST", f"/pages/{page}/archive", {}),
        ("POST", f"/pages/{page}/duplicate", {}),
        ("POST", "/pages", {"id": str(new_id()), "workspace_id": team, "parent_id": page}),
    ]
    for method, path, body in attempts:
        response = await ada.request(method, path, json=body)
        assert (response.status_code, response.json()["code"]) == (409, "page_in_trash"), path


async def test_deleting_for_good(ada: AsyncClient, team: str) -> None:
    a = await create(ada, team, "A")
    b = await create(ada, team, "B", a)

    too_early = await ada.delete(f"/pages/{a}/permanent")
    assert (too_early.status_code, too_early.json()["code"]) == (409, "not_in_trash")
    await ada.delete(f"/pages/{a}")
    assert (await ada.delete(f"/pages/{a}/permanent")).status_code == 204

    assert (await ada.get(f"/pages/{b}")).status_code == 404
    assert await titles(ada, f"/workspaces/{team}/trash") == []


async def test_the_trash_is_emptied_after_30_days(
    ada: AsyncClient, team: str, database: Database
) -> None:
    old, recent = await create(ada, team, "Old"), await create(ada, team, "Recent")
    child = await create(ada, team, "Child", old)
    for page in (old, recent):
        await ada.delete(f"/pages/{page}")
    now = datetime.now(UTC)
    async with database.unit_of_work() as session:
        await session.execute(
            update(Page)
            .where(Page.trash_root_id == uuid.UUID(old))
            .values(deleted_at=now - TRASH_RETENTION - timedelta(minutes=1))
        )
        await PageRepository(session).delete_trashed(now - TRASH_RETENTION)

    assert await titles(ada, f"/workspaces/{team}/trash") == ["Recent"]
    assert (await ada.get(f"/pages/{child}")).status_code == 404


async def test_archive(ada: AsyncClient, team: str) -> None:
    a = await create(ada, team, "A")
    b = await create(ada, team, "B", a)

    assert (await ada.post(f"/pages/{a}/archive")).status_code == 204
    assert await tree(ada, team) == []
    assert await titles(ada, f"/workspaces/{team}/archive") == ["A"]
    assert (await ada.patch(f"/pages/{b}", json={"title": "B2"})).status_code == 200

    assert (await ada.post(f"/pages/{a}/unarchive")).status_code == 204
    assert await tree(ada, team) == ["A", ["B2"]]


# --- Duplicating ---


async def test_duplicate(ada: AsyncClient, team: str) -> None:
    a = await create(ada, team, "A")
    b = await create(ada, team, "B", a)
    await create(ada, team, "C", b)
    deleted = await create(ada, team, "Deleted", a)
    await create(ada, team, "Z")
    await ada.delete(f"/pages/{deleted}")

    response = await ada.post(f"/pages/{a}/duplicate", json={})
    assert response.status_code == 201, response.text
    assert await tree(ada, team) == ["A", ["B", ["C"]], "A (copy)", ["B", ["C"]], "Z"]

    await ada.post(f"/pages/{b}/duplicate", json={"include_subpages": False})
    copied = ["A", ["B", ["C"], "B (copy)"], "A (copy)", ["B", ["C"]], "Z"]
    assert await tree(ada, team) == copied


async def test_a_copy_of_a_private_page_stays_private(
    ada: AsyncClient, bob: AsyncClient, team: str, database: Database
) -> None:
    private = await create(ada, team, "Private")
    await create(ada, team, "Inside", private)
    await make_private(database, private)

    copy = (await ada.post(f"/pages/{private}/duplicate", json={})).json()["id"]

    assert (await bob.get(f"/pages/{copy}")).status_code == 404
    assert await tree(bob, team) == []


# --- Access ---


async def test_members_keep_full_access_to_pages_they_create(
    ada: AsyncClient, bob: AsyncClient, team: str
) -> None:
    await ada.patch(f"/workspaces/{team}", json={"member_default_access": "can_view"})
    hers, his = await create(ada, team, "Hers"), await create(bob, team, "His")

    assert (await bob.get(f"/pages/{hers}")).json()["access"] == "can_view"
    assert (await bob.patch(f"/pages/{hers}", json={"title": "x"})).status_code == 403
    assert (await bob.get(f"/pages/{his}")).json()["access"] == "full_access"
    # Also when a page moves from there to the top.
    below = await create(bob, team, "Below", his)
    assert await move(bob, below, None) == 200
    assert (await bob.get(f"/pages/{below}")).json()["access"] == "full_access"
    # And when it goes down and up again.
    assert await move(bob, below, his) == 200
    assert await move(bob, below, None) == 200


async def test_only_full_access_allows_moving_a_page_to_other_people(
    ada: AsyncClient, bob: AsyncClient, team: str, database: Database
) -> None:
    private = await create(ada, team, "Private")
    inside = await create(ada, team, "Inside", private)
    await make_private(database, private)
    await share(database, team, private, "bob@example.com", "can_edit")

    assert await move(bob, inside, None) == 403
    assert await move(bob, inside, private) == 200
    assert await move(ada, inside, None) == 200


async def test_guests_see_only_what_is_shared(
    ada: AsyncClient, guest: AsyncClient, team: str, database: Database
) -> None:
    hidden = await create(ada, team, "Hidden")
    shared = await create(ada, team, "Shared", hidden)
    await create(ada, team, "Below", shared)
    await share(database, team, shared, "guest@example.com", "can_edit")
    await share(database, team, hidden, None, "full_access")

    assert (await guest.get(f"/pages/{hidden}")).status_code == 404
    body = (await guest.get(f"/pages/{shared}")).json()
    assert (body["access"], body["breadcrumbs"]) == ("can_edit", [])
    assert await tree(guest, team) == []
    assert await tree(guest, team, shared) == ["Below"]
    await create(guest, team, "By the guest", shared)


async def test_access_ends_with_the_membership(
    ada: AsyncClient, guest: AsyncClient, team: str, database: Database
) -> None:
    page = await create(ada, team, "Page")
    await share(database, team, page, "guest@example.com", "can_view")
    assert (await guest.put(f"/pages/{page}/favorite")).status_code == 204
    guest_id = (await guest.get("/users/me")).json()["id"]

    await ada.delete(f"/workspaces/{team}/members/{guest_id}")
    assert (await guest.get(f"/pages/{page}")).status_code == 404

    # Coming back does not bring the old access back.
    await join(ada, team, guest, "guest")
    assert (await guest.get(f"/pages/{page}")).status_code == 404


@pytest.mark.usefixtures("bob", "guest")
@pytest.mark.parametrize("seed", range(5))
async def test_lists_and_single_pages_agree_on_access(
    team: str, database: Database, seed: int
) -> None:
    """The rules exist in Python and in SQL. On random trees, both give the same answer."""
    rng = random.Random(seed)  # noqa: S311
    workspace_id = uuid.UUID(team)
    paths: list[list[uuid.UUID]] = []
    rows: list[dict[str, Any]] = []
    permissions: list[dict[str, Any]] = []
    async with database.unit_of_work() as session:
        members = select(WorkspaceMember.user_id).where(
            WorkspaceMember.workspace_id == workspace_id
        )
        people = list(await session.scalars(members))
        for number in range(80):
            above = rng.choice([[], *paths[-25:]])
            path = [*above, new_id()]
            paths.append(path)
            rows.append(
                {
                    "id": path[-1],
                    "workspace_id": workspace_id,
                    "parent_id": above[-1] if above else None,
                    "path": path,
                    "position": f"a{number:02}",
                    "inherit_permissions": rng.random() > 0.2,
                }
            )
            permissions += [
                {
                    "workspace_id": workspace_id,
                    "page_id": path[-1],
                    "user_id": user_id,
                    "access_level": rng.choice(["can_view", "can_edit", "full_access"]),
                }
                for user_id in (None, *people)
                if rng.random() < 0.08
            ]
        await session.execute(insert(Page), rows)
        await session.execute(insert(PagePermission), permissions)

    async with database.unit_of_work() as session:
        pages = PageRepository(session)
        everything = await pages.list_summaries([path[-1] for path in paths])
        for user_id in people:
            member = await WorkspaceRepository(session).get_membership(workspace_id, user_id)
            assert member is not None
            access = await PageAccess(session).resolve(member, everything)
            visible = {page for page, level in access.items() if level is not AccessLevel.NONE}

            found: set[uuid.UUID] = set()
            for path in paths:
                if len(path) == 1:
                    found |= {page.id for page in await pages.list_subtree(path[0], member, 500)}
            assert found == visible
            for parent_id in (None, *visible):
                children, _ = await pages.list_children(
                    workspace_id, parent_id, member, PageParams(limit=100)
                )
                expected = {page.id for page in everything if page.parent_id == parent_id}
                assert {page.id for page in children} == expected & visible


# --- Favorites and recent pages ---


async def test_favorites(ada: AsyncClient, bob: AsyncClient, team: str) -> None:
    a, b, c = [await create(ada, team, title) for title in "ABC"]
    path = f"/workspaces/{team}/favorites"
    for page in (a, b, c, a):
        assert (await ada.put(f"/pages/{page}/favorite")).status_code == 204

    assert await titles(ada, path) == ["A", "B", "C"]
    assert await titles(bob, path) == []
    assert (await ada.get(f"/pages/{a}")).json()["is_favorite"] is True
    for page, after, expected in ((c, None, "CAB"), (c, a, "ACB"), (a, b, "CBA"), (c, c, "CBA")):
        await ada.post(f"/pages/{page}/favorite/move", json={"after_id": after})
        assert "".join(await titles(ada, path)) == expected

    await ada.delete(f"/pages/{b}")
    await ada.delete(f"/pages/{c}/favorite")
    assert await titles(ada, path) == ["A"]
    gone = await ada.post(f"/pages/{c}/favorite/move", json={"after_id": None})
    assert gone.status_code == 404


async def test_recent_pages(ada: AsyncClient, team: str, database: Database) -> None:
    a, b = await create(ada, team, "A"), await create(ada, team, "B")
    path = f"/workspaces/{team}/recent"
    await ada.post(f"/pages/{a}/visit")
    await ada.post(f"/pages/{b}/visit")
    # Less than a minute later, so nothing is written.
    await ada.post(f"/pages/{a}/visit")
    assert await titles(ada, path) == ["B", "A"]

    async with database.unit_of_work() as session:
        earlier = PageVisit.visited_at - timedelta(minutes=2)
        await session.execute(update(PageVisit).values(visited_at=earlier))
    await ada.post(f"/pages/{a}/visit")
    assert await titles(ada, path) == ["A", "B"]
    await ada.delete(f"/pages/{a}")
    assert await titles(ada, path) == ["B"]


async def test_long_levels_are_read_in_parts(ada: AsyncClient, team: str) -> None:
    for number in range(5):
        await create(ada, team, str(number))
    seen: list[str] = []
    cursor = None
    while True:
        params = {"limit": "2"} | ({"cursor": cursor} if cursor else {})
        body = (await ada.get(f"/workspaces/{team}/pages", params=params)).json()
        seen += [page["title"] for page in body["data"]]
        cursor = body["next_cursor"]
        if cursor is None:
            break

    assert seen == ["0", "1", "2", "3", "4"]


async def test_deleting_a_workspace_deletes_its_pages(
    ada: AsyncClient, team: str, database: Database
) -> None:
    page = await create(ada, team, "Page")
    await ada.delete(f"/workspaces/{team}")
    assert (await ada.get(f"/pages/{page}")).status_code == 404

    async with database.unit_of_work() as session:
        long_ago = datetime(2000, 1, 1, tzinfo=UTC)
        await session.execute(
            update(Workspace).where(Workspace.id == uuid.UUID(team)).values(deleted_at=long_ago)
        )
        await WorkspaceRepository(session).delete_trashed(datetime.now(UTC))
        assert await session.scalar(select(Page.id)) is None
