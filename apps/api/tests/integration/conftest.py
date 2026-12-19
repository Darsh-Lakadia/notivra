"""Real PostgreSQL and Valkey in throwaway containers. Requires Docker."""

import asyncio
from collections.abc import AsyncIterator, Iterator

import pytest
from alembic import command
from alembic.config import Config
from testcontainers.community.postgres import PostgresContainer
from testcontainers.core.container import DockerContainer
from testcontainers.core.wait_strategies import LogMessageWaitStrategy

from app.core.config import Environment, Settings, get_settings
from app.core.db import Database
from tests.conftest import WEB_AND_EMAIL

# Keep in step with infra/compose/compose.dev.yaml.
POSTGRES_IMAGE = "postgres:18-alpine"
VALKEY_IMAGE = "valkey/valkey:9-alpine"


@pytest.fixture(scope="session")
def settings() -> Iterator[Settings]:
    valkey = (
        DockerContainer(VALKEY_IMAGE)
        .with_exposed_ports(6379)
        .waiting_for(LogMessageWaitStrategy("Ready to accept connections"))
    )
    with PostgresContainer(POSTGRES_IMAGE, driver="asyncpg") as postgres, valkey:
        yield Settings.model_validate(
            {
                "environment": Environment.TEST,
                "database_url": postgres.get_connection_url(),
                "valkey_url": (
                    f"redis://{valkey.get_container_host_ip()}:{valkey.get_exposed_port(6379)}/0"
                ),
                **WEB_AND_EMAIL,
            }
        )


@pytest.fixture(scope="session")
def alembic_config(settings: Settings) -> Iterator[Config]:
    """Alembic reads its database URL from the environment, as it does in production."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("ENVIRONMENT", settings.environment)
        patch.setenv("DATABASE_URL", str(settings.database_url))
        patch.setenv("VALKEY_URL", str(settings.valkey_url))
        for name, value in WEB_AND_EMAIL.items():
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
