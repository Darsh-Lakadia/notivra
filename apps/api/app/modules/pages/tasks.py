from datetime import UTC, datetime

from celery import shared_task

from app.core.worker import bridge, get_worker_database
from app.modules.pages.repository import PageRepository
from app.modules.pages.service import TRASH_RETENTION


@shared_task(name="pages.delete_trashed", ignore_result=True)
def delete_trashed_pages() -> None:
    async def run() -> None:
        async with get_worker_database().unit_of_work() as session:
            await PageRepository(session).delete_trashed(datetime.now(UTC) - TRASH_RETENTION)

    bridge.run(run())
