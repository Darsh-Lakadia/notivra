"""Real PostgreSQL, Valkey and file storage in throwaway containers. Requires Docker."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from redis.asyncio import Redis
from sqlalchemy import delete
from testcontainers.community.postgres import PostgresContainer
from testcontainers.core.container import DockerContainer
from testcontainers.core.wait_strategies import HttpWaitStrategy, LogMessageWaitStrategy

from app.core.client_info import ClientInfo
from app.core.config import Environment, Settings, get_settings
from app.core.csrf import CSRF_HEADER, SESSION_COOKIE
from app.core.db import Database
from app.core.security import csrf_token
from app.core.valkey import create_valkey
from app.integrations.storage import Storage, connect_storage
from app.main import create_app
from app.modules.audit.models import AuditLog
from app.modules.files.models import File
from app.modules.sessions.service import SessionService
from app.modules.users.models import User
from app.modules.users.service import UserService
from app.modules.workspaces.models import Workspace
from app.modules.workspaces.service import create_personal_workspace
from tests.client import running_client
from tests.conftest import REQUIRED_SETTINGS

# Keep in step with infra/compose/compose.dev.yaml.
POSTGRES_IMAGE = "postgres:18-alpine"
VALKEY_IMAGE = "valkey/valkey:9-alpine"
STORAGE_IMAGE = "chrislusf/seaweedfs:4.58"


@pytest.fixture(scope="session")
def settings() -> Iterator[Settings]:
    valkey = (
        DockerContainer(VALKEY_IMAGE)
        .with_exposed_ports(6379)
        .waiting_for(LogMessageWaitStrategy("Ready to accept connections"))
    )
    storage = (
        DockerContainer(STORAGE_IMAGE)
        .with_command("server -dir=/data -s3 -s3.port=8333 -master.volumeSizeLimitMB=64")
        .with_env("AWS_ACCESS_KEY_ID", REQUIRED_SETTINGS["s3_access_key_id"])
        .with_env("AWS_SECRET_ACCESS_KEY", REQUIRED_SETTINGS["s3_secret_access_key"])
        .with_exposed_ports(8333)
        .waiting_for(HttpWaitStrategy(8333, "/healthz"))
    )
    with PostgresContainer(POSTGRES_IMAGE, driver="asyncpg") as postgres, valkey, storage:
        yield Settings.model_validate(
            {
                "environment": Environment.TEST,
                "database_url": postgres.get_connection_url(),
                "valkey_url": (
                    f"redis://{valkey.get_container_host_ip()}:{valkey.get_exposed_port(6379)}/0"
                ),
                **REQUIRED_SETTINGS,
                "s3_endpoint_url": (
                    f"http://{storage.get_container_host_ip()}:{storage.get_exposed_port(8333)}"
                ),
            }
        )


@pytest.fixture(scope="session")
def alembic_config(settings: Settings) -> Iterator[Config]:
    """Alembic reads its database URL from the environment, as it does in production."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("ENVIRONMENT", settings.environment)
        patch.setenv("DATABASE_URL", str(settings.database_url))
        patch.setenv("VALKEY_URL", str(settings.valkey_url))
        for name, value in REQUIRED_SETTINGS.items():
            patch.setenv(name.upper(), value)
        get_settings.cache_clear()
        yield Config("alembic.ini")
    get_settings.cache_clear()


@pytest.fixture(scope="session")
async def database(settings: Settings, alembic_config: Config) -> AsyncIterator[Database]:
    """A migrated database."""
    # env.py calls asyncio.run, which needs a thread without a running loop.
    await asyncio.to_thread(command.upgrade, alembic_config, "head")
    database = Database(settings)
    yield database
    await database.dispose()


@pytest.fixture(scope="session")
async def storage(settings: Settings) -> AsyncIterator[Storage]:
    """With the bucket set up."""
    async with connect_storage(settings) as storage:
        await storage.prepare(settings.web_origin)
        yield storage


class RecordingCelery:
    """Stands in for the broker and remembers the jobs."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, tuple[str, ...]]] = []

    def send_task(self, name: str, *, args: tuple[str, ...], queue: str) -> None:
        assert queue
        self.sent.append((name, args))


@pytest.fixture
async def valkey(settings: Settings) -> AsyncIterator[Redis]:
    async with create_valkey(settings) as valkey:
        yield valkey


@pytest.fixture
async def clean_state(database: Database, valkey: Redis) -> None:
    await valkey.flushdb()
    async with database.sessions.begin() as session:
        for model in (File, Workspace, User, AuditLog):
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
async def client(
    app: FastAPI,
    clean_state: None,  # noqa: ARG001
) -> AsyncIterator[AsyncClient]:
    """A visitor who is not signed in. Every test starts without any accounts."""
    async with running_client(app) as client:
        yield client


type SignIn = Callable[[str], Awaitable[AsyncClient]]


@pytest.fixture
async def sign_in(
    app: FastAPI,
    client: AsyncClient,  # noqa: ARG001
    database: Database,
    valkey: Redis,
) -> AsyncIterator[SignIn]:
    """`await sign_in("ada")` creates ada@example.com if needed, and returns their browser.

    It skips the login form, because hashing passwords would make every test slow.
    """
    clients: list[AsyncClient] = []

    async def sign_in(name: str) -> AsyncClient:
        async with database.unit_of_work() as session:
            users = UserService(session)
            email = f"{name}@example.com"
            user = await users.get_by_email(email)
            if user is None:
                user_id = await users.register(
                    email=email, password_hash="unusable", display_name=name.capitalize()
                )
                assert user_id is not None
                user = await users.require(user_id)
                users.mark_email_verified(user)
                await create_personal_workspace(session, user)
            token = SessionService(session, valkey).start(user.id, ClientInfo(None, None))
        browser = AsyncClient(
            transport=ASGITransport(app),
            base_url="http://test/api/v1",
            headers={"Origin": "http://test", CSRF_HEADER: csrf_token(token)},
            cookies={SESSION_COOKIE: token},
        )
        clients.append(browser)
        return browser

    yield sign_in
    for browser in clients:
        await browser.aclose()


async def join(owner: AsyncClient, workspace: str, person: AsyncClient, role: str) -> None:
    """Invite someone to a workspace and accept for them."""
    email = (await person.get("/users/me")).json()["email"]
    body = {"email": email, "role": role}
    invitation = await owner.post(f"/workspaces/{workspace}/invitations", json=body)
    assert invitation.status_code == 201, invitation.text
    accepted = await person.post(f"/invitations/{invitation.json()['id']}/accept")
    assert accepted.status_code == 200, accepted.text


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
