"""Registration, verification, login and logout through the HTTP API."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient, Response
from redis.asyncio import Redis
from sqlalchemy import delete, select, update

from app.core.config import Settings
from app.core.db import Database
from app.core.security import hash_token
from app.core.valkey import create_valkey
from app.main import create_app
from app.modules.audit.models import AuditLog
from app.modules.auth.models import AuthToken, UserSession
from app.modules.auth.service import ACCOUNT_EXISTS_EMAIL_TASK, VERIFICATION_EMAIL_TASK
from app.modules.auth.sessions import ABSOLUTE_LIFETIME, SLIDING_LIFETIME, SessionService
from app.modules.auth.tasks import prepare_verification_email
from app.modules.users.models import User
from tests.client import running_client

EMAIL = "ada@example.com"
PASSWORD = "correct horse battery"
OTHER_PASSWORD = "a completely different one"
REGISTRATION = {"email": EMAIL, "password": PASSWORD, "display_name": "Ada"}

type Verify = Callable[[], Awaitable[str]]


class RecordingCelery:
    def __init__(self) -> None:
        self.sent: list[tuple[str, tuple[str, ...]]] = []

    def send_task(self, name: str, *, args: tuple[str, ...], queue: str) -> None:
        assert queue == "default"
        self.sent.append((name, args))


@pytest.fixture
async def valkey(settings: Settings) -> AsyncIterator[Redis]:
    async with create_valkey(settings) as valkey:
        yield valkey


@pytest.fixture(autouse=True)
async def clean_state(database: Database, valkey: Redis) -> None:
    await valkey.flushdb()
    async with database.sessions.begin() as session:
        for model in (User, AuditLog):
            await session.execute(delete(model))


@pytest.fixture
def jobs() -> RecordingCelery:
    return RecordingCelery()


@pytest.fixture
def app(settings: Settings, jobs: RecordingCelery) -> FastAPI:
    app = create_app(settings)
    app.state.jobs._celery = jobs
    return app


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with running_client(app) as client:
        yield client


async def _token_from_email(database: Database, settings: Settings, address: str = EMAIL) -> str:
    """Do what the worker does, and read the token from the link in the email."""
    email = await prepare_verification_email(database, settings, address)
    assert email is not None
    return email.action_url.partition("#token=")[2]


async def _register(
    client: AsyncClient, database: Database, settings: Settings, **overrides: str
) -> None:
    """Create a verified account."""
    body = REGISTRATION | overrides
    assert (await client.post("/api/v1/auth/register", json=body)).status_code == 202
    token = await _token_from_email(database, settings, body["email"])
    response = await client.post("/api/v1/auth/verify-email", json={"token": token})
    assert response.status_code == 204


async def _login(client: AsyncClient, password: str = PASSWORD, email: str = EMAIL) -> Response:
    response = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    if response.is_success:
        client.headers["X-CSRF-Token"] = client.cookies["csrf"]
    return response


async def _audit_actions(database: Database) -> list[str]:
    async with database.sessions() as session:
        return list(await session.scalars(select(AuditLog.action).order_by(AuditLog.id)))


async def test_the_whole_journey(
    client: AsyncClient, database: Database, settings: Settings, jobs: RecordingCelery
) -> None:
    response = await client.post("/api/v1/auth/register", json=REGISTRATION)
    assert response.status_code == 202
    assert jobs.sent == [(VERIFICATION_EMAIL_TASK, (EMAIL,))]

    token = await _token_from_email(database, settings)
    response = await client.post("/api/v1/auth/verify-email", json={"token": token})
    assert response.status_code == 204

    response = await _login(client)
    assert response.status_code == 200
    user = response.json()
    assert (user["email"], user["display_name"]) == (EMAIL, "Ada")
    assert (await client.get("/api/v1/auth/me")).json() == user

    assert (await client.post("/api/v1/auth/logout")).status_code == 204
    assert not client.cookies
    assert (await client.get("/api/v1/auth/me")).status_code == 401
    assert await _audit_actions(database) == [
        "auth.registered",
        "auth.email_verified",
        "auth.login",
        "auth.logout",
    ]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("email", "not an address"),
        ("password", "too short"),
        ("password", "x" * 129),
        ("display_name", "   "),
        ("display_name", "x" * 101),
    ],
)
async def test_registration_rejects_invalid_input(
    client: AsyncClient, jobs: RecordingCelery, field: str, value: str
) -> None:
    response = await client.post("/api/v1/auth/register", json=REGISTRATION | {field: value})

    assert response.status_code == 422
    assert [error["pointer"] for error in response.json()["errors"]] == [f"/body/{field}"]
    assert jobs.sent == []


async def test_registering_a_taken_address_looks_the_same_but_changes_nothing(
    client: AsyncClient, database: Database, settings: Settings, jobs: RecordingCelery
) -> None:
    new = await client.post("/api/v1/auth/register", json=REGISTRATION)
    token = await _token_from_email(database, settings)
    await client.post("/api/v1/auth/verify-email", json={"token": token})
    jobs.sent.clear()

    # The address is not case-sensitive.
    taken = await client.post(
        "/api/v1/auth/register",
        json=REGISTRATION | {"email": "ADA@example.com", "password": OTHER_PASSWORD},
    )

    assert (taken.status_code, taken.content) == (new.status_code, new.content)
    assert [name for name, _ in jobs.sent] == [ACCOUNT_EXISTS_EMAIL_TASK]
    assert (await _login(client, OTHER_PASSWORD)).status_code == 401
    assert (await _login(client)).status_code == 200


async def test_registering_again_before_verifying_replaces_the_first_attempt(
    client: AsyncClient, database: Database, settings: Settings
) -> None:
    """Someone else may have signed up with this address first, with a password they know."""
    await client.post("/api/v1/auth/register", json=REGISTRATION | {"password": OTHER_PASSWORD})
    first_token = await _token_from_email(database, settings)
    await client.post("/api/v1/auth/register", json=REGISTRATION)

    response = await client.post("/api/v1/auth/verify-email", json={"token": first_token})
    assert response.status_code == 422

    token = await _token_from_email(database, settings)
    await client.post("/api/v1/auth/verify-email", json={"token": token})
    assert (await _login(client, OTHER_PASSWORD)).status_code == 401
    assert (await _login(client)).status_code == 200


async def test_simultaneous_registrations_create_one_account(
    client: AsyncClient, database: Database
) -> None:
    responses = await asyncio.gather(
        *(client.post("/api/v1/auth/register", json=REGISTRATION) for _ in range(3))
    )

    assert [response.status_code for response in responses] == [202, 202, 202]
    async with database.sessions() as session:
        assert len(list(await session.scalars(select(User)))) == 1


async def test_a_verification_link_works_once(
    client: AsyncClient, database: Database, settings: Settings
) -> None:
    await client.post("/api/v1/auth/register", json=REGISTRATION)
    body = {"token": await _token_from_email(database, settings)}

    responses = await asyncio.gather(
        *(client.post("/api/v1/auth/verify-email", json=body) for _ in range(5))
    )

    assert sorted(response.status_code for response in responses) == [204, 422, 422, 422, 422]
    assert {r.json()["code"] for r in responses if r.status_code == 422} == {"invalid_token"}


async def test_an_expired_verification_link_is_rejected(
    client: AsyncClient, database: Database, settings: Settings
) -> None:
    await client.post("/api/v1/auth/register", json=REGISTRATION)
    token = await _token_from_email(database, settings)
    async with database.sessions.begin() as session:
        await session.execute(update(AuthToken).values(expires_at=datetime.now(UTC)))

    response = await client.post("/api/v1/auth/verify-email", json={"token": token})

    assert response.json()["code"] == "invalid_token"
    assert (await _login(client)).json()["code"] == "email_not_verified"


async def test_resending_never_reveals_whether_an_account_exists(
    client: AsyncClient, database: Database, settings: Settings
) -> None:
    await _register(client, database, settings)

    responses = [
        await client.post("/api/v1/auth/resend-verification", json={"email": address})
        for address in (EMAIL, "nobody@example.com")
    ]

    assert {(r.status_code, r.content) for r in responses} == {(202, b"null")}
    # The worker finds nothing to send in either case.
    for address in (EMAIL, "nobody@example.com"):
        assert await prepare_verification_email(database, settings, address) is None


async def test_login_does_not_say_which_part_was_wrong(
    client: AsyncClient, database: Database, settings: Settings
) -> None:
    await _register(client, database, settings)

    wrong_password = await _login(client, OTHER_PASSWORD)
    no_account = await _login(client, email="nobody@example.com")

    def visible(response: Response) -> dict[str, Any]:
        return {k: v for k, v in response.json().items() if k != "request_id"}

    assert wrong_password.status_code == no_account.status_code == 401
    assert visible(wrong_password) == visible(no_account)
    assert not client.cookies
    # Recorded although the request itself was rolled back.
    assert (await _audit_actions(database))[-2:] == ["auth.login_failed"] * 2


async def test_unverified_accounts_cannot_log_in(client: AsyncClient) -> None:
    await client.post("/api/v1/auth/register", json=REGISTRATION)

    right = await _login(client)
    wrong = await _login(client, OTHER_PASSWORD)

    assert (right.status_code, right.json()["code"]) == (403, "email_not_verified")
    # Without the password, nothing about the account is revealed.
    assert (wrong.status_code, wrong.json()["code"]) == (401, "invalid_credentials")


@pytest.mark.parametrize(("base_url", "secure"), [("http://test", False), ("https://test", True)])
async def test_cookie_flags(
    settings: Settings, database: Database, base_url: str, *, secure: bool
) -> None:
    app = create_app(Settings.model_validate(settings.model_dump() | {"web_base_url": base_url}))
    app.state.jobs._celery = RecordingCelery()
    async with running_client(app) as client:
        client.headers["Origin"] = base_url
        await _register(client, database, settings)
        response = await _login(client)

    cookies = {
        c.partition("=")[0]: c.split("; ")[1:] for c in response.headers.get_list("set-cookie")
    }
    common = {"Path=/", "SameSite=lax", f"Max-Age={90 * 24 * 3600}"} | (
        {"Secure"} if secure else set()
    )
    assert {name: set(flags) for name, flags in cookies.items()} == {
        "sid": common | {"HttpOnly"},
        "csrf": common,
    }


async def test_only_the_hash_of_a_session_token_is_stored(
    client: AsyncClient, database: Database, settings: Settings
) -> None:
    await _register(client, database, settings)
    await _login(client)

    async with database.sessions() as session:
        stored = await session.scalar(select(UserSession.token_hash))
    assert stored == hash_token(client.cookies["sid"])


async def test_logging_in_again_ends_the_previous_session(
    client: AsyncClient, database: Database, settings: Settings
) -> None:
    await _register(client, database, settings)
    await _login(client)
    old = client.cookies["sid"]
    assert (await client.get("/api/v1/auth/me")).status_code == 200

    await _login(client)

    assert (await client.get("/api/v1/auth/me")).status_code == 200
    client.cookies.clear()
    response = await client.get("/api/v1/auth/me", headers={"Cookie": f"sid={old}"})
    assert response.status_code == 401


async def test_logout_takes_effect_at_once_everywhere(
    client: AsyncClient, database: Database, settings: Settings
) -> None:
    await _register(client, database, settings)
    await _login(client)
    stolen = {"Cookie": f"sid={client.cookies['sid']}"}
    assert (await client.get("/api/v1/auth/me")).status_code == 200  # now cached

    await client.post("/api/v1/auth/logout")

    assert (await client.get("/api/v1/auth/me", headers=stolen)).status_code == 401


async def test_a_request_racing_with_logout_cannot_revive_the_session(
    client: AsyncClient, database: Database, settings: Settings, valkey: Redis
) -> None:
    await _register(client, database, settings)
    await _login(client)
    token = client.cookies["sid"]

    async with database.sessions() as session:
        slow = SessionService(session, valkey)
        user_session = await slow._sessions.get_active(hash_token(token))
        assert user_session is not None
        await client.post("/api/v1/auth/logout")
        # The slow request read the session before the logout, and caches it only now.
        await slow._write_cache(hash_token(token), user_session)

    async with database.sessions() as session:
        assert await SessionService(session, valkey).resolve(token) is None


async def test_sessions_slide_up_to_the_absolute_limit(
    client: AsyncClient, database: Database, settings: Settings, valkey: Redis
) -> None:
    await _register(client, database, settings)
    await _login(client)
    now = datetime.now(UTC)

    async def age(**values: datetime) -> UserSession:
        await valkey.flushdb()
        async with database.sessions.begin() as session:
            await session.execute(update(UserSession).values(**values))
        assert (await client.get("/api/v1/auth/me")).status_code == 200
        async with database.sessions() as session:
            return (await session.scalars(select(UserSession))).one()

    recent = now - timedelta(minutes=1)
    assert (await age(last_seen_at=recent)).last_seen_at == recent

    user_session = await age(
        last_seen_at=now - timedelta(days=1), expires_at=now + timedelta(days=1)
    )
    assert user_session.last_seen_at >= now
    assert user_session.expires_at >= now + SLIDING_LIFETIME

    cap = now + timedelta(days=2)
    user_session = await age(last_seen_at=now - timedelta(days=1), absolute_expires_at=cap)
    assert user_session.expires_at == cap
    assert timedelta(days=90) == ABSOLUTE_LIFETIME


async def test_an_expired_session_is_rejected(
    client: AsyncClient, database: Database, settings: Settings
) -> None:
    await _register(client, database, settings)
    await _login(client)
    async with database.sessions.begin() as session:
        await session.execute(update(UserSession).values(expires_at=datetime.now(UTC)))

    assert (await client.get("/api/v1/auth/me")).status_code == 401


async def test_sessions_survive_a_cache_outage(
    client: AsyncClient, database: Database, settings: Settings, offline_settings: Settings
) -> None:
    await _register(client, database, settings)
    await _login(client)

    async with create_valkey(offline_settings) as broken, database.sessions() as session:
        assert await SessionService(session, broken).resolve(client.cookies["sid"]) is not None


@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": "https://evil.example"},
        {"Origin": "null"},
        {"Origin": ""},
        {"Origin": "", "Referer": "http://test.evil.example/"},
    ],
)
async def test_requests_from_other_sites_are_refused(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    response = await client.post("/api/v1/auth/register", json=REGISTRATION, headers=headers)

    assert (response.status_code, response.json()["code"]) == (403, "csrf_failed")


async def test_the_referer_stands_in_for_a_missing_origin(client: AsyncClient) -> None:
    headers = {"Origin": "", "Referer": "http://test/register"}

    response = await client.post("/api/v1/auth/register", json=REGISTRATION, headers=headers)

    assert response.status_code == 202


@pytest.mark.parametrize("token", ["", "0" * 64, "ü"])
async def test_signed_in_requests_need_the_csrf_token(
    client: AsyncClient, database: Database, settings: Settings, token: str
) -> None:
    await _register(client, database, settings)
    await _login(client)
    # A matching cookie does not help: the token is derived from the session.
    client.cookies.set("csrf", "0" * 64)

    response = await client.post(
        "/api/v1/auth/logout", headers={b"X-CSRF-Token": token.encode("latin-1")}
    )

    assert response.json()["code"] == "csrf_failed"
    assert (await client.get("/api/v1/auth/me")).status_code == 200


async def test_repeated_wrong_passwords_are_slowed_down(
    client: AsyncClient, database: Database, settings: Settings
) -> None:
    await _register(client, database, settings)
    for _ in range(5):
        assert (await _login(client, OTHER_PASSWORD)).status_code == 401

    blocked = await _login(client)

    assert (blocked.status_code, blocked.json()["code"]) == (429, "rate_limited")
    assert 0 < int(blocked.headers["retry-after"]) <= 60


async def test_a_successful_login_clears_earlier_mistakes(
    client: AsyncClient, database: Database, settings: Settings
) -> None:
    await _register(client, database, settings)
    for _ in range(3):
        for _ in range(4):
            assert (await _login(client, OTHER_PASSWORD)).status_code == 401
        assert (await _login(client)).status_code == 200


async def test_one_address_cannot_be_flooded_with_email(
    client: AsyncClient, jobs: RecordingCelery
) -> None:
    await client.post("/api/v1/auth/register", json=REGISTRATION)
    statuses = [
        (await client.post("/api/v1/auth/resend-verification", json={"email": address})).status_code
        for address in (EMAIL, "ADA@example.com", EMAIL)
    ]

    assert statuses == [202, 202, 429]
    assert len(jobs.sent) == 3
