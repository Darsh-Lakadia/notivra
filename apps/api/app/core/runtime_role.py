"""Gives the database role the app runs as what it needs, and no more.

In production two roles are used: the owner runs the migrations, and the app runs as a role that
can read and write rows but cannot change the schema, and can only add rows to `audit_logs`, so
that nobody who takes over the app can hide what they did (NFR-SEC-04). Run it after every
migration, as the owner, because new tables need the grants too:

    python -m app.core.runtime_role app_runtime
"""

import asyncio
import sys

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from app.core.config import get_settings

_STATEMENTS = (
    "GRANT USAGE ON SCHEMA public TO {role}",
    "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {role}",
    "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {role}",
    "GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO {role}",
    "REVOKE UPDATE, DELETE, TRUNCATE ON audit_logs FROM {role}",
)


async def grant(connection: AsyncConnection, role: str) -> None:
    quoted = connection.dialect.identifier_preparer.quote_identifier(role)
    for statement in _STATEMENTS:
        await connection.execute(text(statement.format(role=quoted)))


async def _main(role: str) -> None:
    engine = create_async_engine(str(get_settings().database_url))
    try:
        async with engine.begin() as connection:
            await grant(connection, role)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python -m app.core.runtime_role <role>")
    asyncio.run(_main(sys.argv[1]))
