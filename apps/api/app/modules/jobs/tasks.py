from celery import shared_task

from app.core.config import get_settings
from app.core.worker import bridge, get_worker_database
from app.integrations.storage import connect_storage
from app.modules.jobs.service import JobService

_BATCH = 100


@shared_task(name="jobs.delete_finished", ignore_result=True)
def delete_finished_jobs() -> None:
    async def run() -> None:
        async with connect_storage(get_settings()) as storage:
            deleted = _BATCH
            while deleted == _BATCH:
                async with get_worker_database().unit_of_work() as session:
                    deleted = await JobService(session).delete_finished(storage, _BATCH)

    bridge.run(run())
