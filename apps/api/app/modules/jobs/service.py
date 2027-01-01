"""The life of a job. Who may start one is decided where it is started."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound, RateLimited
from app.integrations.storage import Storage
from app.modules.jobs.models import Job
from app.modules.jobs.repository import JobRepository

# Jobs one person can have waiting or running at the same time.
MAX_UNFINISHED = 3
# How long exports can be downloaded. The job is deleted with its file.
KEEP_FOR = timedelta(days=7)
EXPORT_TASK = "jobs.export"
IMPORT_TASK = "jobs.import"
DOWNLOAD_SECONDS = 15 * 60


class JobService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._jobs = JobRepository(session)

    async def create(
        self,
        *,
        job_id: uuid.UUID,
        kind: str,
        export_format: str,
        workspace_id: uuid.UUID,
        user_id: uuid.UUID,
        page_id: uuid.UUID,
        params: dict[str, Any],
    ) -> Job:
        if await self._jobs.count_unfinished(user_id) >= MAX_UNFINISHED:
            raise RateLimited(
                "Wait until one of your exports or imports is finished.",
                code="too_many_jobs",
                headers={"Retry-After": "30"},
            )
        job = Job(
            id=job_id,
            kind=kind,
            format=export_format,
            workspace_id=workspace_id,
            user_id=user_id,
            page_id=page_id,
            params=params,
            status="queued",
        )
        self._jobs.add(job)
        await self._session.flush()
        return job

    async def get_own(self, user_id: uuid.UUID, job_id: uuid.UUID) -> Job:
        job = await self._jobs.get(job_id)
        if job is None or job.user_id != user_id:
            raise NotFound("This export or import does not exist.")
        return job

    async def start(self, job_id: uuid.UUID) -> Job | None:
        """In the worker. None when the job is gone or ran already."""
        job = await self._jobs.get(job_id, lock=True)
        if job is None or job.status in {"done", "failed"}:
            return None
        job.status = "running"
        job.started_at = datetime.now(UTC)
        return job

    @staticmethod
    def finish(job: Job, *, warnings: list[str] | None = None) -> None:
        job.status = "done"
        job.warnings = warnings or []
        job.finished_at = datetime.now(UTC)

    @staticmethod
    def fail(job: Job, message: str) -> None:
        job.status = "failed"
        job.error = message
        job.finished_at = datetime.now(UTC)

    async def mark_failed(self, job_id: uuid.UUID, message: str) -> None:
        """After the work failed, in a transaction of its own."""
        job = await self._jobs.get(job_id, lock=True)
        if job is not None and job.status != "done":
            self.fail(job, message)

    async def delete_finished(self, storage: Storage, limit: int) -> int:
        """Old jobs and their files. Returns how many were deleted."""
        jobs = await self._jobs.list_finished(datetime.now(UTC) - KEEP_FOR, limit)
        for job in jobs:
            if job.result_name is not None:
                await storage.delete(job.result_key)
            await self._jobs.delete(job)
        return len(jobs)
