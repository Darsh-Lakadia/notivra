import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.files.models import File


class FileRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, file: File) -> None:
        self._session.add(file)

    async def get(self, file_id: uuid.UUID, *, lock: bool = False) -> File | None:
        return await self._session.get(File, file_id, with_for_update=True if lock else None)

    async def delete(self, file: File) -> None:
        await self._session.delete(file)

    async def list_unfinished(self, before: datetime, limit: int) -> Sequence[File]:
        result = await self._session.scalars(
            select(File)
            .where(File.completed_at.is_(None), File.created_at < before)
            .order_by(File.created_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        return result.all()
