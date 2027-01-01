import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

import structlog
from celery import current_app, shared_task
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.jobs import Jobs
from app.core.worker import bridge, get_worker_database, get_worker_realtime
from app.integrations.storage import Storage, connect_storage
from app.modules.convert.imports import parse_import
from app.modules.convert.pdf_render import render_pdf
from app.modules.documents.service import MENTIONS_TASK
from app.modules.jobs.models import Job
from app.modules.jobs.service import EXPORT_TASK, IMPORT_TASK, JobService
from app.modules.pages.comments import notify_page_mentions
from app.modules.pages.repository import PageRepository
from app.modules.pages.service import TRASH_RETENTION
from app.modules.pages.transfer import JobFailed, run_export, run_import

logger = structlog.stdlib.get_logger(__name__)

# Exports of many pages, and PDFs, take a while.
JOB_SOFT_LIMIT = 10 * 60
JOB_LIMIT = JOB_SOFT_LIMIT + 60
UNEXPECTED_FAILURE = "Something went wrong. Try again, and if it fails again, try fewer pages."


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


type Work = Callable[[AsyncSession, Storage, Job], Awaitable[None]]


def _run_job(job_id: str, work: Work) -> None:
    """The job fails with a message for the user, instead of staying unfinished."""

    async def run() -> None:
        database, key = get_worker_database(), uuid.UUID(job_id)
        async with connect_storage(get_settings()) as storage:
            try:
                async with database.unit_of_work() as session:
                    job = await JobService(session).start(key)
                    if job is not None:
                        await work(session, storage, job)
            except JobFailed as exc:
                async with database.unit_of_work() as session:
                    await JobService(session).mark_failed(key, str(exc))
            except Exception:
                async with database.unit_of_work() as session:
                    await JobService(session).mark_failed(key, UNEXPECTED_FAILURE)
                raise

    bridge.run(run())


@shared_task(
    name=EXPORT_TASK, ignore_result=True, soft_time_limit=JOB_SOFT_LIMIT, time_limit=JOB_LIMIT
)
def export_pages(job_id: str) -> None:
    async def work(session: AsyncSession, storage: Storage, job: Job) -> None:
        await run_export(session, storage, get_worker_realtime(), job, render_pdf)

    _run_job(job_id, work)


@shared_task(
    name=IMPORT_TASK, ignore_result=True, soft_time_limit=JOB_SOFT_LIMIT, time_limit=JOB_LIMIT
)
def import_file(job_id: str) -> None:
    async def work(session: AsyncSession, storage: Storage, job: Job) -> None:
        jobs = Jobs(current_app)
        await run_import(session, storage, get_worker_realtime(), jobs, job, parse_import)

    _run_job(job_id, work)
