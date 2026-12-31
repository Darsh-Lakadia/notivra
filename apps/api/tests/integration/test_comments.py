"""Comments, mentions, notifications, and the events that tell browsers about them."""

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from websockets.asyncio.client import connect

from app.core.config import Settings
from app.core.csrf import SESSION_COOKIE
from app.core.db import Database
from app.core.ids import new_id
from app.modules.documents.service import DocumentService
from app.modules.pages.comments import notify_page_mentions
from tests.integration.browser import ORIGIN, running_gateway
from tests.integration.conftest import SignIn, join
from tests.integration.test_documents import write
from tests.integration.test_pages import create
from tests.integration.test_sharing import me, restrict, share


def text(*parts: str | dict[str, Any]) -> dict[str, Any]:
    """A comment: words, and mentions as {"mention": user id}."""
    content: list[dict[str, Any]] = []
    for part in parts:
        if isinstance(part, str):
            content.append({"type": "text", "text": part})
        else:
            content.append({"type": "mention", "attrs": {"id": part["mention"], "label": "X"}})
    return {"type": "doc", "content": [{"type": "paragraph", "content": content}]}


async def start(person: AsyncClient, page: str, *parts: str | dict[str, Any], **extra: Any) -> Any:
    body = {"id": str(new_id()), "body": text(*parts), **extra}
    response = await person.post(f"/pages/{page}/comments", json=body)
    assert response.status_code == 201, response.text
    return response.json()


async def inbox(person: AsyncClient, workspace: str) -> list[dict[str, Any]]:
    response = await person.get(f"/workspaces/{workspace}/notifications")
    assert response.status_code == 200, response.text
    data: list[dict[str, Any]] = response.json()["data"]
    return data


async def unread(person: AsyncClient, workspace: str) -> int:
    count: int = (await person.get(f"/workspaces/{workspace}/notifications/unread-count")).json()[
        "count"
    ]
    return count


async def test_a_thread_from_start_to_resolved(
    ada: AsyncClient, bob: AsyncClient, team: str
) -> None:
    page = await create(ada, team, "Plan")

    thread = await start(ada, page, "Is this right?", is_inline=True, quote="the plan")
    replied = await bob.post(
        f"/comment-threads/{thread['id']}/comments", json={"body": text("Yes")}
    )
    resolved = await bob.post(f"/comment-threads/{thread['id']}/resolve")

    assert thread["is_inline"] is True
    assert thread["quote"] == "the plan"
    assert [comment["author"]["display_name"] for comment in replied.json()["comments"]] == [
        "Ada",
        "Bob",
    ]
    assert resolved.json()["status"] == "resolved"
    assert resolved.json()["resolved_by"] == await me(bob)
    listed = (await ada.get(f"/pages/{page}/comments", params={"status": "open"})).json()
    assert listed == []
    # Answering opens it again.
    again = await ada.post(f"/comment-threads/{thread['id']}/comments", json={"body": text("No")})
    assert again.json()["status"] == "open"
    assert (await ada.post(f"/comment-threads/{thread['id']}/resolve")).status_code == 200
    reopened = await ada.post(f"/comment-threads/{thread['id']}/reopen")
    assert reopened.json()["status"] == "open"


async def test_only_text_marks_and_mentions_are_kept(ada: AsyncClient, team: str) -> None:
    page = await create(ada, team, "Plan")
    body = {
        "type": "doc",
        "content": [
            {"type": "heading", "content": [{"type": "text", "text": "dropped"}]},
            {
                "type": "paragraph",
                "content": [
                    {
                        "type": "text",
                        "text": "see",
                        "marks": [
                            {"type": "bold"},
                            {"type": "link", "attrs": {"href": "javascript:alert(1)"}},
                            {"type": "textStyle"},
                        ],
                    },
                    {"type": "image", "attrs": {"src": "x"}},
                ],
            },
        ],
    }

    response = await ada.post(f"/pages/{page}/comments", json={"id": str(new_id()), "body": body})

    assert response.json()["comments"][0]["body"] == {
        "type": "doc",
        "content": [
            {
                "type": "paragraph",
                "content": [{"type": "text", "text": "see", "marks": [{"type": "bold"}]}],
            }
        ],
    }
    empty = await ada.post(
        f"/pages/{page}/comments", json={"id": str(new_id()), "body": text("   ")}
    )
    assert (empty.status_code, empty.json()["code"]) == (422, "invalid_comment")


async def test_who_may_comment(ada: AsyncClient, bob: AsyncClient, team: str) -> None:
    page = await create(ada, team, "Plan")
    await restrict(ada, page)
    await share(ada, page, bob, "can_view")
    thread = await start(ada, page, "Hello")

    assert len((await bob.get(f"/pages/{page}/comments")).json()) == 1
    refused = await bob.post(f"/comment-threads/{thread['id']}/comments", json={"body": text("Hi")})
    assert refused.status_code == 403
    await share(ada, page, bob, "can_comment")
    assert (
        await bob.post(f"/comment-threads/{thread['id']}/comments", json={"body": text("Hi")})
    ).status_code == 200
    # Starting a thread with an ID that is taken.
    taken = await bob.post(
        f"/pages/{page}/comments", json={"id": thread["id"], "body": text("Again")}
    )
    assert taken.status_code == 409


async def test_editing_and_deleting(ada: AsyncClient, bob: AsyncClient, team: str) -> None:
    page = await create(ada, team, "Plan")
    thread = await start(bob, page, "First")
    reply = (
        await bob.post(f"/comment-threads/{thread['id']}/comments", json={"body": text("Second")})
    ).json()["comments"][1]

    assert (
        await ada.patch(f"/comments/{reply['id']}", json={"body": text("Changed")})
    ).status_code == 403
    edited = await bob.patch(f"/comments/{reply['id']}", json={"body": text("Changed")})
    assert edited.json()["comments"][1]["edited_at"] is not None
    # Owners and admins can delete what others wrote.
    deleted = await ada.delete(f"/comments/{reply['id']}")
    assert deleted.json()["comments"][1]["deleted_at"] is not None
    assert deleted.json()["comments"][1]["body"] == {"type": "doc", "content": []}
    # The last comment takes the thread with it.
    last = await bob.delete(f"/comments/{thread['comments'][0]['id']}")
    assert last.status_code == 200
    assert last.json() is None
    assert (await ada.get(f"/pages/{page}/comments")).json() == []


async def test_mentions_notify_only_people_who_can_open_the_page(
    ada: AsyncClient, bob: AsyncClient, sign_in: SignIn, team: str
) -> None:
    carol = await sign_in("carol")
    await join(ada, team, carol, "member")
    stranger = await sign_in("eve")
    page = await create(ada, team, "Salaries")
    await restrict(ada, page)
    await share(ada, page, bob, "can_view")

    thread = await start(
        ada,
        page,
        "Please look ",
        {"mention": await me(bob)},
        {"mention": await me(carol)},
        {"mention": await me(stranger)},
        {"mention": await me(ada)},
    )

    # The latest first, after the one about sharing the page.
    [notification, shared] = await inbox(bob, team)
    assert shared["type"] == "share"
    assert notification["type"] == "mention"
    assert notification["page"]["title"] == "Salaries"
    assert notification["actor"]["display_name"] == "Ada"
    assert notification["thread_id"] == thread["id"]
    assert notification["excerpt"] == "Please look @X@X@X@X"
    assert await inbox(carol, team) == []
    assert await inbox(ada, team) == []
    # Losing access hides it.
    bob_id = await me(bob)
    entries = (await ada.get(f"/pages/{page}/sharing")).json()["entries"]
    entry = next(item for item in entries if item["user"] and item["user"]["id"] == bob_id)
    await ada.delete(f"/pages/{page}/permissions/{entry['id']}")
    assert await inbox(bob, team) == []


async def test_replies_notify_the_others_in_the_thread(
    ada: AsyncClient, bob: AsyncClient, sign_in: SignIn, team: str
) -> None:
    carol = await sign_in("carol")
    await join(ada, team, carol, "member")
    page = await create(ada, team, "Plan")
    thread = await start(ada, page, "Thoughts?")
    await bob.post(f"/comment-threads/{thread['id']}/comments", json={"body": text("Fine")})

    await carol.post(
        f"/comment-threads/{thread['id']}/comments",
        json={"body": text("Agreed ", {"mention": await me(bob)})},
    )

    assert [item["type"] for item in await inbox(ada, team)] == ["comment_reply", "comment_reply"]
    # Bob was mentioned the second time: one notification for it, not two.
    assert [item["type"] for item in await inbox(bob, team)] == ["mention"]
    assert await inbox(carol, team) == []


async def test_reading_notifications(ada: AsyncClient, bob: AsyncClient, team: str) -> None:
    page = await create(ada, team, "Plan")
    for _ in range(3):
        await start(ada, page, "Look ", {"mention": await me(bob)})
    first, *_ = await inbox(bob, team)
    assert await unread(bob, team) == 3

    marked = await bob.post(f"/workspaces/{team}/notifications/{first['id']}/read")

    assert marked.status_code == 204
    assert await unread(bob, team) == 2
    only_unread = await bob.get(f"/workspaces/{team}/notifications", params={"unread": True})
    assert first["id"] not in {item["id"] for item in only_unread.json()["data"]}
    await bob.post(f"/workspaces/{team}/notifications/read")
    assert await unread(bob, team) == 0
    # Somebody else's are not touched.
    assert (
        await ada.post(f"/workspaces/{team}/notifications/{first['id']}/read")
    ).status_code == 204
    assert (await inbox(bob, team))[-1]["read_at"] is not None


async def test_sharing_a_page_with_someone_tells_them(
    ada: AsyncClient, bob: AsyncClient, team: str
) -> None:
    page = await create(ada, team, "Plan")

    await share(ada, page, bob, "can_comment")
    await share(ada, page, bob, "can_edit")

    [notification] = await inbox(bob, team)
    assert (notification["type"], notification["access_level"]) == ("share", "can_comment")


async def test_mentions_in_a_page_notify_once(
    app: FastAPI, ada: AsyncClient, bob: AsyncClient, team: str, database: Database
) -> None:
    page = await create(ada, team, "Plan")
    bob_id = uuid.UUID(await me(bob))
    await write(database, uuid.UUID(page), lambda tab: tab.append("mention", id=str(bob_id)))

    async with database.unit_of_work() as session:
        mentioned = await DocumentService(session).derive(uuid.UUID(page))
        await notify_page_mentions(session, app.state.realtime, uuid.UUID(page), mentioned)

    assert mentioned == {bob_id}
    [notification] = await inbox(bob, team)
    assert (notification["type"], notification["page"]["id"]) == ("mention", page)
    async with database.unit_of_work() as session:
        assert await DocumentService(session).derive(uuid.UUID(page)) == set()


@pytest.fixture
async def events_gateway(settings: Settings, database: Database) -> AsyncIterator[str]:  # noqa: ARG001
    async with running_gateway(settings) as address:
        yield address


async def test_browsers_hear_about_changes(
    events_gateway: str, ada: AsyncClient, bob: AsyncClient, team: str
) -> None:
    cookie = f"{SESSION_COOKIE}={bob.cookies[SESSION_COOKIE]}"
    async with connect(
        f"{events_gateway}/ws/events",
        origin=ORIGIN,  # type: ignore[arg-type]
        additional_headers={"Cookie": cookie},
    ) as socket:
        # Subscribed once the server read the session.
        await asyncio.sleep(0.5)
        page = await create(ada, team, "Plan")
        await start(ada, page, "Look ", {"mention": await me(bob)})

        received = [json.loads(await asyncio.wait_for(socket.recv(), 5)) for _ in range(3)]

    assert {(event["type"], event.get("page_id")) for event in received} == {
        ("pages", None),
        ("comments", page),
        ("notifications", page),
    }
    assert all(event["workspace_id"] == team for event in received)


async def test_events_need_a_session(events_gateway: str) -> None:
    async with connect(f"{events_gateway}/ws/events", origin=ORIGIN) as socket:  # type: ignore[arg-type]
        await socket.wait_closed()
    assert socket.close_code == 4401
