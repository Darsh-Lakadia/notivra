"""Worker and scheduler processes: `celery -A app.workers.main worker` (or `beat`)."""

from typing import Any

from celery.signals import setup_logging, worker_process_shutdown

from app.core.celery import create_celery
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.worker import close_worker

settings = get_settings()
celery = create_celery(settings)
celery.autodiscover_tasks(["app.modules.auth"])


# Connecting to this signal also stops Celery from installing its own log handlers.
@setup_logging.connect
def _configure_logging(**_: Any) -> None:
    configure_logging(level=settings.log_level, json=settings.log_json)


@worker_process_shutdown.connect
def _close_worker(**_: Any) -> None:
    close_worker()
