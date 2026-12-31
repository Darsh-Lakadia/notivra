import asyncio
from collections.abc import Awaitable

import structlog
from botocore.exceptions import BotoCoreError, ClientError
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.db import Database
from app.integrations.storage import Storage
from app.modules.health.schemas import CheckStatus, Readiness

CHECK_TIMEOUT_SECONDS = 2

logger = structlog.stdlib.get_logger(__name__)


class HealthService:
    def __init__(self, database: Database, valkey: Redis, storage: Storage | None) -> None:
        """`storage` is None in processes that do not use it, such as the realtime gateway."""
        self._database = database
        self._valkey = valkey
        self._storage = storage

    async def readiness(self) -> Readiness:
        checks: dict[str, Awaitable[None]] = {
            "database": self._query_database(),
            "valkey": self._ping_valkey(),
        }
        if self._storage is not None:
            checks["storage"] = self._storage.check()
        results = await asyncio.gather(*(self._run(name, check) for name, check in checks.items()))
        statuses: dict[str, CheckStatus] = dict(zip(checks, results, strict=True))
        return Readiness(
            status="ok" if all(status == "ok" for status in statuses.values()) else "failed",
            checks=statuses,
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
        except (SQLAlchemyError, RedisError, BotoCoreError, ClientError, OSError) as exc:
            # TimeoutError is an OSError.
            logger.warning("readiness_check_failed", check=name, error=repr(exc))
            return "failed"
        return "ok"
