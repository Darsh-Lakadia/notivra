import asyncio

from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.core.db import Database


async def test_migrations_are_reversible_and_match_the_models(
    alembic_config: Config, database: Database
) -> None:
    try:
        await asyncio.to_thread(command.downgrade, alembic_config, "base")
        await asyncio.to_thread(command.upgrade, alembic_config, "head")
        # Fails when a model changed without a migration.
        await asyncio.to_thread(command.check, alembic_config)
    finally:
        # Open connections remember types that were just dropped and created again. Other tests
        # fail with "cache lookup failed for type" unless they are closed, also after a failure.
        await database.engine.dispose()


async def test_f_unaccent_is_usable_in_an_index(database: Database) -> None:
    async with database.engine.begin() as connection:
        assert await connection.scalar(text("SELECT f_unaccent('Crème Brûlée')")) == "Creme Brulee"
        # PostgreSQL accepts only IMMUTABLE functions here.
        await connection.execute(text("CREATE TEMP TABLE t (title text)"))
        await connection.execute(text("CREATE INDEX ON t (f_unaccent(title))"))
