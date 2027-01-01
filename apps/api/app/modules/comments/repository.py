import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.comments.models import Comment, CommentThread

# On a page, before people have to resolve some.
MAX_THREADS = 500


class CommentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, item: CommentThread | Comment) -> None:
        self._session.add(item)

    async def list_threads(self, page_id: uuid.UUID, status: str | None) -> Sequence[CommentThread]:
        query = (
            select(CommentThread)
            .where(CommentThread.page_id == page_id)
            .options(selectinload(CommentThread.comments).joinedload(Comment.author))
            .order_by(CommentThread.created_at, CommentThread.id)
            .limit(MAX_THREADS)
        )
        if status is not None:
            query = query.where(CommentThread.status == status)
        return (await self._session.scalars(query)).all()

    async def get_thread(self, thread_id: uuid.UUID, *, lock: bool = False) -> CommentThread | None:
        query = (
            select(CommentThread)
            .where(CommentThread.id == thread_id)
            .options(selectinload(CommentThread.comments).joinedload(Comment.author))
        )
        if lock:
            query = query.with_for_update(of=CommentThread)
        return await self._session.scalar(query)

    async def get_comment(self, comment_id: uuid.UUID) -> Comment | None:
        return await self._session.scalar(
            select(Comment).where(Comment.id == comment_id).options(selectinload(Comment.author))
        )

    async def participants(self, thread_id: uuid.UUID) -> set[uuid.UUID]:
        """Who wrote in the thread, besides those whose comments are deleted."""
        rows = await self._session.scalars(
            select(Comment.author_id).where(
                Comment.thread_id == thread_id,
                Comment.author_id.is_not(None),
                Comment.deleted_at.is_(None),
            )
        )
        return {author for author in rows if author is not None}

    async def delete_thread(self, thread: CommentThread) -> None:
        await self._session.delete(thread)
