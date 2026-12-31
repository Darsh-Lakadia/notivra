import uuid
from datetime import UTC, datetime

from celery import shared_task

from app.core.worker import bridge, get_worker_database, get_worker_realtime
from app.modules.documents.service import MENTIONS_TASK
from app.modules.pages.comments import notify_page_mentions
from app.modules.pages.repository import PageRepository
from app.modules.pages.service import TRASH_RETENTION


@shared_task(name="pages.delete_trashed", ignore_result=True)
def delete_trashed_pages() -> None:
    async def run() -> None:
        async with get_worker_database().unit_of_work() as session:
            await PageRepository(session).delete_trashed(datetime.now(UTC) - TRASH_RETENTION)

    bridge.run(run())


@shared_task(name=MENTIONS_TASK, ignore_result=True)
def notify_mentions(page_id: str, *user_ids: str) -> None:
    async def run() -> None:
        async with get_worker_database().unit_of_work() as session:
            await notify_page_mentions(
                session, get_worker_realtime(), uuid.UUID(page_id), map(uuid.UUID, user_ids)
            )

    bridge.run(run())
