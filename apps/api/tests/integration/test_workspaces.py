"""Workspaces, members and invitations. Who may do what is in test_permissions.py."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select, update

from app.core.config import Settings
from app.core.db import Database
from app.modules.workspaces.models import Workspace, WorkspaceInvitation, WorkspaceMember
from app.modules.workspaces.repository import WorkspaceRepository
from app.modules.workspaces.service import DELETED_RETENTION, INVITATION_EMAIL_TASK
from app.modules.workspaces.tasks import prepare_invitation_email
from tests.integration.conftest import RecordingCelery, SignIn, join


@pytest.fixture
async def ada(sign_in: SignIn) -> AsyncClient:
    return await sign_in("ada")


@pytest.fixture
async def bob(sign_in: SignIn) -> AsyncClient:
    return await sign_in("bob")


@pytest.fixture
async def team(ada: AsyncClient) -> str:
    response = await ada.post("/workspaces", json={"name": " Team ", "icon": "🚀"})
    assert response.status_code == 201
    workspace: dict[str, str] = response.json()
    assert (workspace["name"], workspace["icon"], workspace["role"]) == ("Team", "🚀", "owner")
    return workspace["id"]


async def _user_id(browser: AsyncClient) -> str:
    user_id: str = (await browser.get("/users/me")).json()["id"]
    return user_id


async def _invite(browser: AsyncClient, team: str, email: str, role: str = "member") -> str:
    body = {"email": email, "role": role}
    response = await browser.post(f"/workspaces/{team}/invitations", json=body)
    assert response.status_code == 201, response.text
    invitation_id: str = response.json()["id"]
    return invitation_id


async def _names(browser: AsyncClient) -> list[str]:
    return [item["name"] for item in (await browser.get("/workspaces")).json()["data"]]


async def test_the_last_opened_workspace_comes_first(ada: AsyncClient, team: str) -> None:
    assert await _names(ada) == ["Ada's space", "Team"]

    assert (await ada.post(f"/workspaces/{team}/open")).status_code == 204

    assert await _names(ada) == ["Team", "Ada's space"]


async def test_settings(ada: AsyncClient, team: str) -> None:
    changes = {"name": "Core", "member_default_access": "can_view", "members_can_invite": True}
    response = await ada.patch(f"/workspaces/{team}", json=changes)
    assert response.status_code == 200
    assert (response.json() | changes) == response.json()

    # Only the icon can be removed.
    workspace = (await ada.patch(f"/workspaces/{team}", json={"name": None, "icon": None})).json()
    assert (workspace["name"], workspace["icon"]) == ("Core", None)


@pytest.mark.parametrize(
    "changes", [{"name": ""}, {"name": "x" * 101}, {"member_default_access": "none"}]
)
async def test_invalid_settings(ada: AsyncClient, team: str, changes: dict[str, str]) -> None:
    assert (await ada.patch(f"/workspaces/{team}", json=changes)).status_code == 422


async def test_a_deleted_workspace_can_be_restored_until_it_is_purged(
    ada: AsyncClient, bob: AsyncClient, team: str, database: Database
) -> None:
    await join(ada, team, bob, "member")
    assert (await ada.delete(f"/workspaces/{team}")).status_code == 204
    assert (await ada.get(f"/workspaces/{team}")).status_code == 404
    assert "Team" not in await _names(bob)
    assert (await bob.get("/workspaces?deleted=true")).json()["data"] == []
    assert (await bob.post(f"/workspaces/{team}/restore")).status_code == 404

    [deleted] = (await ada.get("/workspaces?deleted=true")).json()["data"]
    assert deleted["id"] == team
    assert (await ada.post(f"/workspaces/{team}/restore")).status_code == 200
    assert "Team" in await _names(bob)

    await ada.delete(f"/workspaces/{team}")
    await _purge(database)
    assert (await ada.get("/workspaces?deleted=true")).json()["data"] != []
    async with database.sessions.begin() as session:
        old = datetime.now(UTC) - DELETED_RETENTION - timedelta(minutes=1)
        await session.execute(
            update(Workspace).where(Workspace.id == uuid.UUID(team)).values(deleted_at=old)
        )
    await _purge(database)
    assert (await ada.get("/workspaces?deleted=true")).json()["data"] == []


async def _purge(database: Database) -> None:
    async with database.unit_of_work() as session:
        await WorkspaceRepository(session).delete_trashed(datetime.now(UTC) - DELETED_RETENTION)


async def test_a_personal_workspace_stays_personal(ada: AsyncClient) -> None:
    [personal] = (await ada.get("/workspaces")).json()["data"]
    path = f"/workspaces/{personal['id']}"
    body = {"email": "bob@example.com", "role": "member"}

    for response in (await ada.delete(path), await ada.post(f"{path}/invitations", json=body)):
        assert (response.status_code, response.json()["code"]) == (409, "personal_workspace")


async def test_inviting_someone_with_an_account(
    ada: AsyncClient,
    bob: AsyncClient,
    team: str,
    database: Database,
    settings: Settings,
    jobs: RecordingCelery,
) -> None:
    invitation = await _invite(ada, team, "BOB@example.com", "admin")
    assert jobs.sent == [(INVITATION_EMAIL_TASK, (invitation,))]
    email = await prepare_invitation_email(database, settings, uuid.UUID(invitation))
    assert email is not None
    assert (email.to, email.subject) == ("BOB@example.com", "Ada invited you to Team")

    [received] = (await bob.get("/invitations")).json()["data"]
    assert (received["workspace"]["name"], received["role"]) == ("Team", "admin")
    assert received["inviter"]["display_name"] == "Ada"
    assert (await bob.get(f"/workspaces/{team}")).status_code == 404

    joined = await bob.post(f"/invitations/{invitation}/accept")

    assert (joined.status_code, joined.json()["role"]) == (200, "admin")
    assert (await bob.get("/invitations")).json()["data"] == []
    assert (await bob.post(f"/invitations/{invitation}/accept")).status_code == 404
    members = (await ada.get(f"/workspaces/{team}/members")).json()["data"]
    assert [(m["user"]["display_name"], m["role"]) for m in members] == [
        ("Ada", "owner"),
        ("Bob", "admin"),
    ]
    body = {"email": "bob@example.com", "role": "member"}
    again = await ada.post(f"/workspaces/{team}/invitations", json=body)
    assert (again.status_code, again.json()["code"]) == (409, "already_member")


async def test_an_invitation_waits_for_someone_without_an_account(
    ada: AsyncClient, team: str, sign_in: SignIn
) -> None:
    invitation = await _invite(ada, team, "carol@example.com")

    carol = await sign_in("carol")

    assert [item["id"] for item in (await carol.get("/invitations")).json()["data"]] == [invitation]


async def test_an_invitation_is_only_for_its_address(
    ada: AsyncClient, bob: AsyncClient, team: str
) -> None:
    invitation = await _invite(ada, team, "carol@example.com")

    assert (await bob.get("/invitations")).json()["data"] == []
    for answer in ("accept", "decline"):
        assert (await bob.post(f"/invitations/{invitation}/{answer}")).status_code == 404


async def test_declined_withdrawn_replaced_and_expired_invitations_are_closed(
    ada: AsyncClient, bob: AsyncClient, team: str, database: Database, settings: Settings
) -> None:
    declined = await _invite(ada, team, "bob@example.com")
    assert (await bob.post(f"/invitations/{declined}/decline")).status_code == 204

    withdrawn = await _invite(ada, team, "bob@example.com")
    path = f"/workspaces/{team}/invitations"
    assert (await ada.delete(f"{path}/{withdrawn}")).status_code == 204
    assert (await ada.delete(f"{path}/{withdrawn}")).status_code == 404
    assert await prepare_invitation_email(database, settings, uuid.UUID(withdrawn)) is None

    replaced = await _invite(ada, team, "bob@example.com")
    expired = await _invite(ada, team, "bob@example.com", "guest")
    open_ids = [item["id"] for item in (await ada.get(path)).json()["data"]]
    assert open_ids == [expired]
    async with database.sessions.begin() as session:
        await session.execute(
            update(WorkspaceInvitation)
            .where(WorkspaceInvitation.id == uuid.UUID(expired))
            .values(expires_at=datetime.now(UTC))
        )

    assert (await bob.get("/invitations")).json()["data"] == []
    for invitation in (declined, withdrawn, replaced, expired):
        assert (await bob.post(f"/invitations/{invitation}/accept")).status_code == 404


async def test_transferring_a_workspace(ada: AsyncClient, bob: AsyncClient, team: str) -> None:
    await join(ada, team, bob, "member")
    path, ada_id, bob_id = f"/workspaces/{team}/members", await _user_id(ada), await _user_id(bob)
    # The only owner can neither leave nor step down.
    for response in (
        await ada.delete(f"{path}/{ada_id}"),
        await ada.patch(f"{path}/{ada_id}", json={"role": "member"}),
    ):
        assert (response.status_code, response.json()["code"]) == (409, "workspace_needs_owner")

    assert (await ada.patch(f"{path}/{bob_id}", json={"role": "owner"})).status_code == 200

    members = (await ada.get(path)).json()["data"]
    roles = {member["user"]["display_name"]: member["role"] for member in members}
    assert roles == {"Ada": "admin", "Bob": "owner"}
    assert (await ada.delete(f"{path}/{ada_id}")).status_code == 204
    assert (await ada.get(f"/workspaces/{team}")).status_code == 404


async def test_simultaneous_transfers_leave_one_owner(
    ada: AsyncClient, bob: AsyncClient, team: str, sign_in: SignIn, database: Database
) -> None:
    carol = await sign_in("carol")
    for browser in (bob, carol):
        await join(ada, team, browser, "member")
    heirs = [await _user_id(bob), await _user_id(carol)]

    responses = await asyncio.gather(
        *(ada.patch(f"/workspaces/{team}/members/{heir}", json={"role": "owner"}) for heir in heirs)
    )

    # Whoever comes second is no longer the owner.
    assert sorted(response.status_code for response in responses) == [200, 403]
    async with database.sessions() as session:
        owners = await session.scalars(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == uuid.UUID(team), WorkspaceMember.role == "owner"
            )
        )
        assert len(list(owners)) == 1


async def test_invitations_are_limited(ada: AsyncClient, team: str) -> None:
    body = {"email": "bob@example.com", "role": "member"}
    statuses = [
        (await ada.post(f"/workspaces/{team}/invitations", json=body)).status_code for _ in range(6)
    ]
    assert statuses == [201] * 5 + [429]


async def test_members_can_be_searched(ada: AsyncClient, bob: AsyncClient, team: str) -> None:
    await join(ada, team, bob, "member")

    async def search(text: str) -> list[str]:
        found = await ada.get(f"/workspaces/{team}/members", params={"q": text, "limit": 10})
        return [member["user"]["display_name"] for member in found.json()["data"]]

    assert await search("BO") == ["Bob"]
    assert await search("ada@") == ["Ada"]
    assert await search("%") == []
    assert len(await search("")) == 2
