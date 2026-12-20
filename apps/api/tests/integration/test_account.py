"""Password reset, profile, email changes, devices and deleting an account."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select, update

from app.core.config import Settings
from app.core.db import Database
from app.core.security import hash_password
from app.integrations.email import Email
from app.modules.audit.models import AuditLog
from app.modules.auth.models import AuthToken
from app.modules.auth.repository import TokenRepository
from app.modules.auth.service import CHANGE_EMAIL_TASK, NOTICE_EMAIL_TASK, RESET_EMAIL_TASK
from app.modules.auth.tasks import prepare_change_email, prepare_reset_email
from app.modules.sessions.models import UserSession
from app.modules.sessions.repository import SessionRepository
from app.modules.users.models import User
from tests.integration.conftest import RecordingCelery, SignIn

PASSWORD = "correct horse battery"
NEW_PASSWORD = "an entirely new password"


@pytest.fixture
async def ada(sign_in: SignIn, database: Database) -> AsyncClient:
    browser = await sign_in("ada")
    async with database.unit_of_work() as session:
        await session.execute(update(User).values(password_hash=await hash_password(PASSWORD)))
    return browser


def _token(email: Email | None) -> str:
    assert email is not None
    return email.action_url.partition("#token=")[2]


async def _can_log_in(client: AsyncClient, password: str, email: str = "ada@example.com") -> bool:
    response = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    client.cookies.clear()
    return response.is_success


async def _sign_in_count(database: Database) -> int:
    async with database.sessions() as session:
        user_id = await session.scalar(select(User.id).where(User.email == "ada@example.com"))
        assert user_id is not None
        return len(await SessionRepository(session).list_active(user_id))


async def test_resetting_a_password_ends_every_session(
    client: AsyncClient,
    ada: AsyncClient,
    sign_in: SignIn,
    database: Database,
    settings: Settings,
    jobs: RecordingCelery,
) -> None:
    phone = await sign_in("ada")
    response = await client.post("/api/v1/auth/forgot-password", json={"email": "ADA@example.com"})
    assert response.status_code == 202
    assert jobs.sent == [(RESET_EMAIL_TASK, ("ADA@example.com",))]
    older = _token(await prepare_reset_email(database, settings, "ada@example.com"))
    token = _token(await prepare_reset_email(database, settings, "ada@example.com"))

    async def reset(token: str, password: str = NEW_PASSWORD) -> int:
        body = {"token": token, "password": password}
        return (await client.post("/api/v1/auth/reset-password", json=body)).status_code

    assert await reset(token, "short") == 422
    assert await reset(token) == 204

    assert [await reset(token), await reset(older)] == [422, 422]
    assert [(await browser.get("/users/me")).status_code for browser in (ada, phone)] == [401, 401]
    assert not await _can_log_in(client, PASSWORD)
    assert await _can_log_in(client, NEW_PASSWORD)
    assert jobs.sent[-1] == (NOTICE_EMAIL_TASK, ("ada@example.com", "password_changed"))


async def test_asking_for_a_reset_reveals_nothing(
    client: AsyncClient, database: Database, settings: Settings, jobs: RecordingCelery
) -> None:
    response = await client.post(
        "/api/v1/auth/forgot-password", json={"email": "nobody@example.com"}
    )

    assert (response.status_code, response.content) == (202, b"null")
    assert len(jobs.sent) == 1
    assert await prepare_reset_email(database, settings, "nobody@example.com") is None


@pytest.mark.usefixtures("ada")
async def test_a_reset_link_expires_and_fits_only_its_purpose(
    client: AsyncClient, database: Database, settings: Settings
) -> None:
    token = _token(await prepare_reset_email(database, settings, "ada@example.com"))
    verify = await client.post("/api/v1/auth/verify-email", json={"token": token})
    assert verify.json()["code"] == "invalid_token"

    async with database.sessions.begin() as session:
        await session.execute(update(AuthToken).values(expires_at=datetime.now(UTC)))
    response = await client.post(
        "/api/v1/auth/reset-password", json={"token": token, "password": NEW_PASSWORD}
    )
    assert response.json()["code"] == "invalid_token"


async def test_a_reset_also_activates_an_unverified_account(
    client: AsyncClient, database: Database, settings: Settings
) -> None:
    body = {"email": "eve@example.com", "password": PASSWORD, "display_name": "Eve"}
    await client.post("/api/v1/auth/register", json=body)
    token = _token(await prepare_reset_email(database, settings, "eve@example.com"))

    await client.post("/api/v1/auth/reset-password", json={"token": token, "password": PASSWORD})

    await client.post("/api/v1/auth/login", json=body)
    workspaces = (await client.get("/api/v1/workspaces")).json()["data"]
    assert [(w["name"], w["is_personal"], w["role"]) for w in workspaces] == [
        ("Eve's space", True, "owner")
    ]


async def test_profile(ada: AsyncClient) -> None:
    changes = {"display_name": " Ada L. ", "locale": "en-GB", "timezone": "Europe/London"}
    response = await ada.patch("/users/me", json=changes)
    assert response.status_code == 200

    # Fields that are left out stay. A name cannot be removed, a preference can.
    await ada.patch("/users/me", json={"display_name": None, "locale": None})

    user = (await ada.get("/users/me")).json()
    assert user["display_name"] == "Ada L."
    assert (user["locale"], user["timezone"]) == (None, "Europe/London")


@pytest.mark.parametrize(
    "changes",
    [{"timezone": "Mars/Olympus"}, {"locale": "english please"}, {"display_name": ""}],
)
async def test_invalid_profile_values_are_rejected(
    ada: AsyncClient, changes: dict[str, str]
) -> None:
    assert (await ada.patch("/users/me", json=changes)).status_code == 422


async def test_changing_the_password_keeps_only_this_session(
    client: AsyncClient, ada: AsyncClient, sign_in: SignIn
) -> None:
    phone = await sign_in("ada")
    body = {"current_password": "wrong", "new_password": NEW_PASSWORD}
    wrong = await ada.post("/users/me/password", json=body)
    assert (wrong.status_code, wrong.json()["code"]) == (403, "wrong_password")

    response = await ada.post("/users/me/password", json=body | {"current_password": PASSWORD})

    assert response.status_code == 204
    assert (await ada.get("/users/me")).status_code == 200
    assert (await phone.get("/users/me")).status_code == 401
    assert await _can_log_in(client, NEW_PASSWORD)


async def test_password_confirmation_cannot_be_guessed(ada: AsyncClient) -> None:
    body = {"password": "wrong"}
    statuses = [(await ada.post("/users/me/delete", json=body)).status_code for _ in range(6)]
    assert statuses == [403] * 5 + [429]


async def test_changing_the_email_address(
    client: AsyncClient,
    ada: AsyncClient,
    database: Database,
    settings: Settings,
    jobs: RecordingCelery,
) -> None:
    user_id = (await ada.get("/users/me")).json()["id"]
    # Someone registered with the new address, but could not verify it.
    squatter = {"email": "new@example.com", "password": PASSWORD, "display_name": "Mallory"}
    await client.post("/api/v1/auth/register", json=squatter)

    body = {"email": "new@example.com", "password": PASSWORD}
    assert (await ada.post("/users/me/email", json=body)).status_code == 202
    assert jobs.sent[-1] == (CHANGE_EMAIL_TASK, (user_id, "new@example.com"))
    async with database.sessions() as session:
        user = await session.scalar(select(User).where(User.email == "ada@example.com"))
    assert user is not None
    email = await prepare_change_email(database, settings, user.id, "new@example.com")
    assert email is not None
    assert email.to == "new@example.com"
    assert (await ada.get("/users/me")).json()["email"] == "ada@example.com"

    response = await client.post("/api/v1/auth/confirm-email-change", json={"token": _token(email)})

    assert response.status_code == 204
    assert (await ada.get("/users/me")).json()["email"] == "new@example.com"
    assert jobs.sent[-1] == (NOTICE_EMAIL_TASK, ("ada@example.com", "email_changed"))
    assert await _can_log_in(client, PASSWORD, "new@example.com")


async def test_a_taken_address_is_only_revealed_to_its_owner(
    client: AsyncClient,
    ada: AsyncClient,
    sign_in: SignIn,
    database: Database,
    settings: Settings,
) -> None:
    async with database.sessions() as session:
        user_id = await session.scalar(select(User.id))
    assert user_id is not None
    pending = await prepare_change_email(database, settings, user_id, "bob@example.com")
    await sign_in("bob")

    body = {"email": "bob@example.com", "password": PASSWORD}
    assert (await ada.post("/users/me/email", json=body)).status_code == 202
    email = await prepare_change_email(database, settings, user_id, "bob@example.com")
    assert email is not None
    assert "already have" in email.subject

    # The address was free when this link was sent, and is not any more.
    response = await client.post(
        "/api/v1/auth/confirm-email-change", json={"token": _token(pending)}
    )
    assert response.json()["code"] == "invalid_token"
    assert (await ada.get("/users/me")).json()["email"] == "ada@example.com"


async def test_devices_can_be_listed_and_signed_out(
    ada: AsyncClient, sign_in: SignIn, database: Database
) -> None:
    phone, tablet, bob = await sign_in("ada"), await sign_in("ada"), await sign_in("bob")
    await phone.get("/users/me")  # now cached
    sessions = (await ada.get("/auth/sessions")).json()["data"]
    assert len(sessions) == 3
    assert [item["is_current"] for item in sessions].count(True) == 1
    own = (await phone.get("/auth/sessions")).json()["data"]
    [phone_id] = [item["id"] for item in own if item["is_current"]]

    assert (await bob.delete(f"/auth/sessions/{phone_id}")).status_code == 404
    assert (await ada.delete(f"/auth/sessions/{phone_id}")).status_code == 204
    assert (await phone.get("/users/me")).status_code == 401
    assert (await ada.delete(f"/auth/sessions/{phone_id}")).status_code == 404

    assert (await ada.delete("/auth/sessions")).status_code == 204
    assert (await tablet.get("/users/me")).status_code == 401
    assert (await ada.get("/users/me")).status_code == 200
    assert (await bob.get("/users/me")).status_code == 200
    assert await _sign_in_count(database) == 1


async def test_deleting_an_account(
    client: AsyncClient,
    ada: AsyncClient,
    sign_in: SignIn,
    database: Database,
    jobs: RecordingCelery,
) -> None:
    phone, bob = await sign_in("ada"), await sign_in("bob")
    workspace = (await ada.post("/workspaces", json={"name": "Team"})).json()["id"]
    invitation = await ada.post(
        f"/workspaces/{workspace}/invitations", json={"email": "bob@example.com", "role": "member"}
    )
    await bob.post(f"/invitations/{invitation.json()['id']}/accept")

    refused = await ada.post("/users/me/delete", json={"password": PASSWORD})
    assert (refused.status_code, refused.json()["code"]) == (409, "owns_shared_workspace")
    bob_id = (await bob.get("/users/me")).json()["id"]
    await ada.patch(f"/workspaces/{workspace}/members/{bob_id}", json={"role": "owner"})

    response = await ada.post("/users/me/delete", json={"password": PASSWORD})

    assert response.status_code == 204
    assert [(await browser.get("/users/me")).status_code for browser in (ada, phone)] == [401, 401]
    assert not await _can_log_in(client, PASSWORD)
    assert len((await bob.get(f"/workspaces/{workspace}/members")).json()["data"]) == 1
    assert jobs.sent[-1] == (NOTICE_EMAIL_TASK, ("ada@example.com", "account_deleted"))
    async with database.sessions() as session:
        actions = list(await session.scalars(select(AuditLog.action)))
    assert "account.deleted" in actions


async def test_cleanup_removes_only_what_has_ended(
    ada: AsyncClient, sign_in: SignIn, database: Database, settings: Settings
) -> None:
    await sign_in("ada")
    await ada.delete("/auth/sessions")
    await prepare_reset_email(database, settings, "ada@example.com")
    async with database.sessions.begin() as session:
        await session.execute(
            update(AuthToken).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
    await prepare_reset_email(database, settings, "ada@example.com")

    async with database.unit_of_work() as session:
        await SessionRepository(session).delete_ended()
        await TokenRepository(session).delete_ended()

    async with database.sessions() as session:
        assert len(list(await session.scalars(select(UserSession)))) == 1
        assert len(list(await session.scalars(select(AuthToken)))) == 1


@pytest.mark.usefixtures("ada")
async def test_simultaneous_resets_with_one_link_succeed_once(
    client: AsyncClient, database: Database, settings: Settings
) -> None:
    token = _token(await prepare_reset_email(database, settings, "ada@example.com"))

    responses = await asyncio.gather(
        *(
            client.post("/api/v1/auth/reset-password", json={"token": token, "password": password})
            for password in (NEW_PASSWORD, PASSWORD)
        )
    )

    assert sorted(response.status_code for response in responses) == [204, 422]
