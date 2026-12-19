import asyncio
from collections.abc import Awaitable

import structlog
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.db import Database
from app.modules.health.schemas import CheckStatus, Readiness

CHECK_TIMEOUT_SECONDS = 2

logger = structlog.stdlib.get_logger(__name__)


class HealthService:
    def __init__(self, database: Database, valkey: Redis) -> None:
        self._database = database
        self._valkey = valkey

    async def readiness(self) -> Readiness:
        database, valkey = await asyncio.gather(
            self._run("database", self._query_database()),
            self._run("valkey", self._ping_valkey()),
        )
        return Readiness(
            status="ok" if database == valkey == "ok" else "failed",
            checks={"database": database, "valkey": valkey},
        )

    async def _query_database(self) -> None:
        async with self._database.engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    async def _ping_valkey(self) -> None:
        await self._valkey.ping()

    @staticmethod
    async def _run(name: str, check: Awaitable[None]) -> CheckStatus:
        try:
            async with asyncio.timeout(CHECK_TIMEOUT_SECONDS):
                await check
        except (SQLAlchemyError, RedisError, OSError) as exc:
            # TimeoutError is an OSError.
            logger.warning("readiness_check_failed", check=name, error=repr(exc))
            return "failed"
        return "ok"
