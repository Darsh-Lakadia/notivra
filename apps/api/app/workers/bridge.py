"""Runs async code inside synchronous Celery tasks."""

import asyncio
from collections.abc import Coroutine
from typing import Any


class AsyncBridge:
    """One event loop per worker process.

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
