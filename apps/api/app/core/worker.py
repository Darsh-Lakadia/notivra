"""What a Celery worker process shares between its tasks."""

import asyncio
from collections.abc import Coroutine
from functools import lru_cache
from typing import Any

from app.core.config import get_settings
from app.core.db import Database
from app.core.realtime import Realtime
from app.core.valkey import create_valkey


class AsyncBridge:
    """Runs async code inside synchronous tasks, on one event loop per worker process.

    Connection pools are tied to the loop that created them, so `asyncio.run` per task would
    break them. A worker process runs one task at a time, so one loop is enough.
    """

    def __init__(self) -> None:
        self._runner: asyncio.Runner | None = None

    def run[T](self, coroutine: Coroutine[Any, Any, T]) -> T:
        if self._runner is None:
            self._runner = asyncio.Runner()
        loop = self._runner.get_loop()
        task = loop.create_task(coroutine)
        try:
            return loop.run_until_complete(task)
        finally:
            # A Celery soft time limit interrupts the loop with an exception and leaves the task
            # suspended. Cancel it so its cleanup (rollback, closing connections) runs now.
            if not task.done():
                task.cancel()
                loop.run_until_complete(asyncio.wait([task]))

    def close(self) -> None:
        if self._runner is not None:
            self._runner.close()
            self._runner = None


# The instance that tasks use: `bridge.run(service.do_work())`.
bridge = AsyncBridge()


@lru_cache(maxsize=1)
def get_worker_database() -> Database:
    """Created on first use, which is after Celery has forked its worker processes."""
    return Database(get_settings())


@lru_cache(maxsize=1)
def get_worker_realtime() -> Realtime:
    """For tasks whose changes browsers should hear about."""
    return Realtime(create_valkey(get_settings()))


def close_worker() -> None:
    if get_worker_realtime.cache_info().currsize:
        bridge.run(get_worker_realtime().close())
        get_worker_realtime.cache_clear()
    if get_worker_database.cache_info().currsize:
        bridge.run(get_worker_database().dispose())
        get_worker_database.cache_clear()
    bridge.close()
