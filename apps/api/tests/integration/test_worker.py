"""A real Celery worker consuming from a real broker, running async database code."""

import asyncio

import pytest
from celery.contrib.testing.worker import start_worker
from sqlalchemy import text

from app.core.config import Settings
from app.core.db import Database
from app.workers.bridge import AsyncBridge
from app.workers.celery_app import QueueName, create_celery


@pytest.mark.parametrize("queue", list(QueueName))
async def test_task_runs_async_code_on_a_pooled_connection(
    settings: Settings, queue: QueueName
) -> None:
    celery = create_celery(settings)
    bridge = AsyncBridge()
    database = Database(settings)

    async def query(value: int) -> int:
        async with database.sessions() as session:
            doubled: int = await session.scalar(
                text("SELECT CAST(:value AS int) * 2"), {"value": value}
            )
            return doubled

    @celery.task(name="tests.double", shared=False)
    def double(value: int) -> int:
        return bridge.run(query(value))

    def exercise() -> list[int]:
        with start_worker(
            celery, pool="solo", perform_ping_check=False, queues=[queue.value], loglevel="WARNING"
        ):
            # Two tasks: the second reuses the connection that the first left in the pool, which
            # fails if each task gets its own event loop.
            return [
                double.apply_async(args=(value,), queue=queue.value).get(timeout=20)
                for value in (2, 5)
            ]

    try:
        assert await asyncio.to_thread(exercise) == [4, 10]
    finally:
        await asyncio.to_thread(bridge.run, database.dispose())
        await asyncio.to_thread(bridge.close)
