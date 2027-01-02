"""The role the app runs as in production can add audit entries but not change or remove them."""

import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import Settings
from app.core.db import Database
from app.core.runtime_role import grant


async def test_the_runtime_role_can_only_add_audit_entries(
    settings: Settings, database: Database
) -> None:
    role = f"runtime_{uuid.uuid4().hex[:8]}"
    async with database.engine.begin() as connection:
        await connection.execute(text(f"CREATE ROLE {role} LOGIN PASSWORD 'runtime'"))
        await grant(connection, role)
    url = settings.database_url.unicode_string().split("@", 1)[1]
    engine = create_async_engine(f"postgresql+asyncpg://{role}:runtime@{url}")
    try:
        async with engine.begin() as connection:
            await connection.execute(
                text("INSERT INTO audit_logs (action) VALUES ('test.runtime_role')")
            )
            await connection.execute(text("SELECT count(*) FROM pages"))
        for statement in (
            "UPDATE audit_logs SET action = 'changed'",
            "DELETE FROM audit_logs",
            "TRUNCATE audit_logs",
            "CREATE TABLE sneaky (id int)",
        ):
            async with engine.connect() as connection:
                with pytest.raises(ProgrammingError, match="permission denied"):
                    await connection.execute(text(statement))
    finally:
        await engine.dispose()
        async with database.engine.begin() as connection:
            await connection.execute(
                text("DELETE FROM audit_logs WHERE action = 'test.runtime_role'")
            )
            await connection.execute(text(f"DROP OWNED BY {role}"))
            await connection.execute(text(f"DROP ROLE {role}"))
