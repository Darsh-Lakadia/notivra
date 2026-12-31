"""Comments on pages, and who hears about them."""

import uuid
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import PageAction, page_allows
from app.core.errors import Conflict, NotFound, PermissionDenied, ValidationFailed
from app.core.realtime import Event, EventType, Realtime
from app.core.security import Actor
from app.modules.comments.content import CommentBody, InvalidComment, clean_body
from app.modules.comments.models import Comment, CommentThread
from app.modules.comments.repository import CommentRepository
from app.modules.notifications.service import NotificationService, excerpt
from app.modules.pages.models import Page
from app.modules.pages.repository import PageRepository
from app.modules.pages.service import PageAccess, PageGrant

# More would be a message to everybody, which mentions are not for.
MAX_MENTIONS = 50
MAX_QUOTE = 500


class PageComments:
    def __init__(self, session: AsyncSession, *, realtime: Realtime) -> None:
        self._session = session
        self._comments = CommentRepository(session)
        self._access = PageAccess(session)
        self._notifications = NotificationService(session, realtime)
        self._realtime = realtime

    async def list(
        self, actor: Actor, page_id: uuid.UUID, status: str | None
    ) -> Sequence[CommentThread]:
        await self._access.authorize(actor, page_id, PageAction.VIEW)
        return await self._comments.list_threads(page_id, status)

    async def start(
        self,
        actor: Actor,
        page_id: uuid.UUID,
        *,
        thread_id: uuid.UUID,
        is_inline: bool,
        quote: str | None,
        body: dict[str, Any],
    ) -> CommentThread:
        grant = await self._access.authorize(actor, page_id, PageAction.COMMENT)
        content = _clean(body)
        if await self._comments.get_thread(thread_id) is not None:
            raise Conflict("This thread exists already.", code="thread_exists")
        thread = CommentThread(
            id=thread_id,
            workspace_id=grant.page.workspace_id,
            page_id=page_id,
            is_inline=is_inline,
            quote=quote[:MAX_QUOTE] if is_inline and quote else None,
            created_by=actor.user_id,
        )
        self._comments.add(thread)
        await self._session.flush()
        comment = self._add_comment(thread, actor, content)
        await self._tell(grant.page, thread, comment, content, actor, replied=False)
        return await self._reload(thread.id)

    async def reply(
        self, actor: Actor, thread_id: uuid.UUID, body: dict[str, Any]
    ) -> CommentThread:
        thread, grant = await self._thread(actor, thread_id, PageAction.COMMENT, lock=True)
        content = _clean(body)
        comment = self._add_comment(thread, actor, content)
        # A reply asks for an answer, so the thread is open again.
        if thread.status == "resolved":
            thread.status, thread.resolved_by, thread.resolved_at = "open", None, None
        await self._tell(grant.page, thread, comment, content, actor, replied=True)
        return await self._reload(thread.id)

    async def edit(
        self, actor: Actor, comment_id: uuid.UUID, body: dict[str, Any]
    ) -> CommentThread:
        comment = await self._own_comment(actor, comment_id)
        if comment.author_id != actor.user_id:
            raise PermissionDenied("Only who wrote a comment can change it.")
        content = _clean(body)
        # Only people who were not mentioned before hear about it.
        before = set(_mentioned(comment))
        comment.body, comment.body_text = content.body, content.text
        comment.edited_at = datetime.now(UTC)
        thread, grant = await self._thread(actor, comment.thread_id, PageAction.COMMENT)
        await self._tell_mentioned(
            grant.page, thread, comment, content, actor, skip=before | {actor.user_id}
        )
        self._changed(grant.page)
        return await self._reload(thread.id)

    async def delete(self, actor: Actor, comment_id: uuid.UUID) -> CommentThread | None:
        """The thread without the comment, or None when it was the last one."""
        comment = await self._own_comment(actor, comment_id)
        thread, grant = await self._thread(actor, comment.thread_id, PageAction.VIEW, lock=True)
        if comment.author_id != actor.user_id and not _manages(grant):
            raise PermissionDenied("Only who wrote a comment can delete it.")
        comment.deleted_at = datetime.now(UTC)
        comment.body, comment.body_text = {"type": "doc", "content": []}, ""
        self._changed(grant.page)
        if all(item.deleted_at is not None for item in thread.comments):
            await self._comments.delete_thread(thread)
            return None
        return await self._reload(thread.id)

    async def set_status(
        self, actor: Actor, thread_id: uuid.UUID, *, resolved: bool
    ) -> CommentThread:
        thread, grant = await self._thread(actor, thread_id, PageAction.COMMENT, lock=True)
        if resolved and thread.status == "open":
            thread.status, thread.resolved_by = "resolved", actor.user_id
            thread.resolved_at = datetime.now(UTC)
        elif not resolved and thread.status == "resolved":
            thread.status, thread.resolved_by, thread.resolved_at = "open", None, None
        self._changed(grant.page)
        return await self._reload(thread.id)

    async def delete_thread(self, actor: Actor, thread_id: uuid.UUID) -> None:
        thread, grant = await self._thread(actor, thread_id, PageAction.VIEW, lock=True)
        if thread.created_by != actor.user_id and not _manages(grant):
            raise PermissionDenied("Only who started a thread can delete it.")
        await self._comments.delete_thread(thread)
        self._changed(grant.page)

    # --- Helpers ---

    async def _thread(
        self, actor: Actor, thread_id: uuid.UUID, action: PageAction, *, lock: bool = False
    ) -> tuple[CommentThread, PageGrant]:
        thread = await self._comments.get_thread(thread_id, lock=lock)
        if thread is None:
            raise NotFound("This thread does not exist.")
        try:
            grant = await self._access.authorize(actor, thread.page_id, action)
        except NotFound:
            raise NotFound("This thread does not exist.") from None
        return thread, grant

    async def _own_comment(self, actor: Actor, comment_id: uuid.UUID) -> Comment:
        comment = await self._comments.get_comment(comment_id)
        if comment is None or comment.deleted_at is not None:
            raise NotFound("This comment does not exist.")
        # Whether the actor may see it at all.
        await self._thread(actor, comment.thread_id, PageAction.VIEW)
        return comment

    def _add_comment(self, thread: CommentThread, actor: Actor, content: CommentBody) -> Comment:
        comment = Comment(
            thread_id=thread.id,
            workspace_id=thread.workspace_id,
            author_id=actor.user_id,
            body=content.body,
            body_text=content.text,
        )
        self._comments.add(comment)
        return comment

    async def _tell(
        self,
        page: Page,
        thread: CommentThread,
        comment: Comment,
        content: CommentBody,
        actor: Actor,
        *,
        replied: bool,
    ) -> None:
        await self._session.flush()
        mentioned = await self._tell_mentioned(
            page, thread, comment, content, actor, skip={actor.user_id}
        )
        if replied:
            others = await self._comments.participants(thread.id)
            if thread.created_by is not None:
                others.add(thread.created_by)
            self._notifications.notify(
                await self._access.readers(page, others - mentioned),
                type="comment_reply",
                workspace_id=page.workspace_id,
                page_id=page.id,
                actor_id=actor.user_id,
                payload=_payload(thread, comment, content),
            )
        self._changed(page)

    async def _tell_mentioned(
        self,
        page: Page,
        thread: CommentThread,
        comment: Comment,
        content: CommentBody,
        actor: Actor,
        *,
        skip: set[uuid.UUID],
    ) -> set[uuid.UUID]:
        """Only people who can open the page hear about it. Returns who was told."""
        await self._session.flush()
        wanted = [user for user in content.mentions if user not in skip][:MAX_MENTIONS]
        readers = await self._access.readers(page, wanted)
        self._notifications.notify(
            readers,
            type="mention",
            workspace_id=page.workspace_id,
            page_id=page.id,
            actor_id=actor.user_id,
            payload=_payload(thread, comment, content),
        )
        return readers

    async def _reload(self, thread_id: uuid.UUID) -> CommentThread:
        await self._session.flush()
        self._session.expire_all()
        thread = await self._comments.get_thread(thread_id)
        if thread is None:
            raise NotFound("This thread does not exist.")
        return thread

    def _changed(self, page: Page) -> None:
        self._realtime.notify_workspace(
            self._session,
            Event(type=EventType.COMMENTS, workspace_id=page.workspace_id, page_id=page.id),
        )


def _clean(body: dict[str, Any]) -> CommentBody:
    try:
        return clean_body(body)
    except InvalidComment as exc:
        raise ValidationFailed(str(exc), code="invalid_comment") from None


def _mentioned(comment: Comment) -> list[uuid.UUID]:
    try:
        return clean_body(comment.body).mentions
    except InvalidComment:
        return []


def _manages(grant: PageGrant) -> bool:
    return page_allows(grant.access, PageAction.MANAGE)


def _payload(thread: CommentThread, comment: Comment, content: CommentBody) -> dict[str, Any]:
    return {
        "thread_id": str(thread.id),
        "comment_id": str(comment.id),
        "excerpt": excerpt(content.text),
    }


async def notify_page_mentions(
    session: AsyncSession, realtime: Realtime, page_id: uuid.UUID, user_ids: Iterable[uuid.UUID]
) -> None:
    """People who were mentioned in the content of a page, if they can open it. The last person
    who edited the page mentioned them."""
    page = await PageRepository(session).get(page_id)
    if page is None or page.deleted_at is not None:
        return
    readers = await PageAccess(session).readers(page, list(user_ids)[:MAX_MENTIONS])
    NotificationService(session, realtime).notify(
        readers,
        type="mention",
        workspace_id=page.workspace_id,
        page_id=page.id,
        actor_id=page.updated_by,
    )
