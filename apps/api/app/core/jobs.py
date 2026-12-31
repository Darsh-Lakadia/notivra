"""Handing work to the Celery workers."""

import asyncio

import structlog
from celery import Celery
from kombu.exceptions import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.celery import QueueName
from app.core.db import after_commit

logger = structlog.stdlib.get_logger(__name__)


class Jobs:
    """Enqueues tasks by name, because the API process does not load the task modules."""

    def __init__(self, celery: Celery) -> None:
        self._celery = celery

    def enqueue(
        self,
        session: AsyncSession,
        task: str,
        *args: str,
        queue: QueueName = QueueName.DEFAULT,
    ) -> None:
        """Runs after the commit: a worker must never see a job before the data it needs."""

        async def send() -> None:
            # Publishing blocks on the network.
            await asyncio.to_thread(self._celery.send_task, task, args=args, queue=queue.value)

        after_commit(session, send)

    async def send(self, task: str, *args: str, queue: QueueName) -> bool:
        """Enqueue right away. Returns False when the queue cannot be reached."""
        try:
            await asyncio.to_thread(self._celery.send_task, task, args=args, queue=queue.value)
        except OperationalError as exc:
            logger.warning("enqueue_failed", task=task, error=repr(exc))
            return False
        return True
