"""Worker and scheduler processes: `celery -A app.workers.main worker` (or `beat`)."""

from typing import Any

from celery.schedules import crontab
from celery.signals import setup_logging, worker_process_shutdown

from app.core.celery import QueueName, create_celery
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.worker import close_worker

settings = get_settings()
celery = create_celery(settings)
celery.autodiscover_tasks(
    [
        "app.modules.auth",
        "app.modules.documents",
        "app.modules.pages",
        "app.modules.sessions",
        "app.modules.workspaces",
    ]
)
celery.conf.beat_schedule = {
    name: {"task": name, "schedule": schedule, "options": {"queue": QueueName.MAINTENANCE.value}}
    for name, schedule in {
        "auth.delete_ended_tokens": crontab(minute="10", hour="*"),
        "sessions.delete_ended": crontab(minute="20", hour="*"),
        "documents.compact_all": crontab(minute="50", hour="2"),
        "workspaces.delete_trashed": crontab(minute="30", hour="3"),
        "pages.delete_trashed": crontab(minute="40", hour="3"),
    }.items()
}


# Connecting to this signal also stops Celery from installing its own log handlers.
@setup_logging.connect
def _configure_logging(**_: Any) -> None:
    configure_logging(level=settings.log_level, json=settings.log_json)


@worker_process_shutdown.connect
def _close_worker(**_: Any) -> None:
    close_worker()
