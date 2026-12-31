import uuid

from celery import shared_task

from app.core.config import get_settings
from app.core.worker import bridge, get_worker_database
from app.integrations.storage import connect_storage
from app.modules.files.service import PREVIEW_TASK, FileService

_BATCH = 100


@shared_task(name="files.delete_unfinished", ignore_result=True)
def delete_unfinished_uploads() -> None:
    async def run() -> None:
        async with connect_storage(get_settings()) as storage:
            deleted = _BATCH
            while deleted == _BATCH:
                async with get_worker_database().unit_of_work() as session:
                    deleted = await FileService(session, storage).delete_unfinished(_BATCH)

    bridge.run(run())


@shared_task(name="files.delete_unused", ignore_result=True)
def delete_unused_files() -> None:
    async def run() -> None:
        async with connect_storage(get_settings()) as storage:
            deleted = _BATCH
            while deleted == _BATCH:
                async with get_worker_database().unit_of_work() as session:
                    deleted = await FileService(session, storage).delete_unused(_BATCH)

    bridge.run(run())


@shared_task(name=PREVIEW_TASK, ignore_result=True)
def make_preview(file_id: str) -> None:
    async def run() -> None:
        async with (
            connect_storage(get_settings()) as storage,
            get_worker_database().unit_of_work() as session,
        ):
            await FileService(session, storage).make_preview(uuid.UUID(file_id))

    bridge.run(run())
