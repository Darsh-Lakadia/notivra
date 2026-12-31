import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import Text, Uuid, case, column, exists, func, or_, select, table
from sqlalchemy.dialects.postgresql import ARRAY, array
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.files.models import File

# What shows files. Read here, because those modules use this one.
_references = table(
    "document_references",
    column("page_id", Uuid),
    column("target_type", Text),
    column("target_id", Uuid),
)
_revisions = table("page_revisions", column("page_id", Uuid), column("file_ids", ARRAY(Uuid())))
_pages = table(
    "pages", column("id", Uuid), column("icon_file_id", Uuid), column("cover_file_id", Uuid)
)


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

    async def list_unused(self, before: datetime, limit: int) -> Sequence[File]:
        """Complete files that no page, no version of a page and no icon or cover shows."""
        referenced = select(_references.c.target_id).where(
            _references.c.target_type == "file", _references.c.target_id == File.id
        )
        in_revision = select(_revisions.c.page_id).where(
            _revisions.c.file_ids.contains(array([File.id]))
        )
        on_page = select(_pages.c.id).where(
            or_(_pages.c.icon_file_id == File.id, _pages.c.cover_file_id == File.id)
        )
        result = await self._session.scalars(
            select(File)
            .where(
                File.completed_at.is_not(None),
                File.created_at < before,
                ~exists(referenced),
                ~exists(in_revision),
                ~exists(on_page),
            )
            .order_by(File.created_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        return result.all()

    async def usage(self, workspace_id: uuid.UUID) -> list[tuple[str, int, int]]:
        """The number and size of complete files of each kind."""
        kind = case(
            (File.content_type.startswith("image/"), "image"),
            (File.content_type.startswith("video/"), "video"),
            (File.content_type.startswith("audio/"), "audio"),
            (File.content_type == "application/pdf", "pdf"),
            else_="other",
        )
        rows = await self._session.execute(
            select(kind, func.count(), func.coalesce(func.sum(File.size_bytes), 0))
            .where(File.workspace_id == workspace_id, File.completed_at.is_not(None))
            .group_by(kind)
            .order_by(kind)
        )
        return [(name, int(count), int(size)) for name, count, size in rows]

    async def largest(self, workspace_id: uuid.UUID, limit: int) -> Sequence[File]:
        result = await self._session.scalars(
            select(File)
            .where(File.workspace_id == workspace_id, File.completed_at.is_not(None))
            .order_by(File.size_bytes.desc(), File.id)
            .limit(limit)
        )
        return result.all()
