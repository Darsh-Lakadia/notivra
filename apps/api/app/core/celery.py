"""Celery configuration. The process entry point is app.workers.main."""

from enum import StrEnum

from celery import Celery
from kombu import Queue

from app.core.config import Settings


class QueueName(StrEnum):
    REALTIME = "realtime"
    DEFAULT = "default"
    FILES = "files"
    EXPORTS = "exports"
    MAINTENANCE = "maintenance"


def create_celery(settings: Settings) -> Celery:
    celery = Celery("app", broker=str(settings.valkey_url), backend=str(settings.valkey_url))
    celery.conf.update(
        task_queues=[Queue(name.value) for name in QueueName],
        task_default_queue=QueueName.DEFAULT.value,
        # A typo in a queue name fails instead of creating a queue no worker reads.
        task_create_missing_queues=False,
        # Tasks are idempotent, so one lost with its worker is safe to run again.
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        worker_prefetch_multiplier=1,
        task_soft_time_limit=60,
        task_time_limit=90,
        result_expires=3600,
        broker_connection_retry_on_startup=True,
        timezone="UTC",
    )
    return celery
