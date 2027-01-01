import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.jobs.models import Job


class JobRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, job: Job) -> None:
        self._session.add(job)

    async def get(self, job_id: uuid.UUID, *, lock: bool = False) -> Job | None:
        return await self._session.get(Job, job_id, with_for_update=lock)

    async def count_unfinished(self, user_id: uuid.UUID) -> int:
        count = await self._session.scalar(
            select(func.count())
            .select_from(Job)
            .where(Job.user_id == user_id, Job.status.in_(("queued", "running")))
        )
        return count or 0

    async def list_finished(self, before: datetime, limit: int) -> Sequence[Job]:
        result = await self._session.scalars(
            select(Job).where(Job.finished_at < before).order_by(Job.finished_at).limit(limit)
        )
        return result.all()

    async def delete(self, job: Job) -> None:
        await self._session.delete(job)
