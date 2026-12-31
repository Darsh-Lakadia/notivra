import uuid
from datetime import UTC, datetime, timedelta

from celery import current_app, shared_task

from app.core.celery import QueueName
from app.core.worker import bridge, get_worker_database
from app.modules.documents.repository import DocumentRepository
from app.modules.documents.service import DERIVE_TASK, MENTIONS_TASK, DocumentService


def _derive(page_id: str, *, compact: bool) -> None:
    async def run() -> set[uuid.UUID]:
        async with get_worker_database().unit_of_work() as session:
            return await DocumentService(session).derive(uuid.UUID(page_id), compact=compact)

    if mentioned := bridge.run(run()):
        # After the commit, so that the mentions are there to be read.
        current_app.send_task(
            MENTIONS_TASK,
            args=(page_id, *sorted(map(str, mentioned))),
            queue=QueueName.DEFAULT.value,
        )


@shared_task(name=DERIVE_TASK, ignore_result=True)
def derive_document(page_id: str) -> None:
    _derive(page_id, compact=False)


@shared_task(name="documents.compact", ignore_result=True)
def compact_document(page_id: str) -> None:
    _derive(page_id, compact=True)


@shared_task(name="documents.compact_all", ignore_result=True)
def compact_documents() -> None:
    """One task per page, so that a page that fails does not stop the others."""

    async def find() -> list[uuid.UUID]:
        async with get_worker_database().unit_of_work() as session:
            before = datetime.now(UTC) - timedelta(hours=1)
            return list(await DocumentRepository(session).list_edited(before))

    for page_id in bridge.run(find()):
        compact_document.apply_async(args=(str(page_id),), queue=QueueName.MAINTENANCE.value)


@shared_task(name="documents.thin_revisions", ignore_result=True)
def thin_revisions() -> None:
    async def run() -> None:
        async with get_worker_database().unit_of_work() as session:
            await DocumentService(session).thin_revisions()

    bridge.run(run())
