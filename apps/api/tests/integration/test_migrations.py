import asyncio

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.core.db import Database


@pytest.mark.usefixtures("database")
async def test_migrations_are_reversible_and_match_the_models(alembic_config: Config) -> None:
    await asyncio.to_thread(command.downgrade, alembic_config, "base")
    await asyncio.to_thread(command.upgrade, alembic_config, "head")
    # Fails when a model changed without a migration.
    await asyncio.to_thread(command.check, alembic_config)


async def test_f_unaccent_is_usable_in_an_index(database: Database) -> None:
    async with database.engine.begin() as connection:
        assert await connection.scalar(text("SELECT f_unaccent('Crème Brûlée')")) == "Creme Brulee"
        # PostgreSQL accepts only IMMUTABLE functions here.
        await connection.execute(text("CREATE TEMP TABLE t (title text)"))
        await connection.execute(text("CREATE INDEX ON t (f_unaccent(title))"))
