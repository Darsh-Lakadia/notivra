"""The files on pages: who may upload, see and delete them."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import PageAction, WorkspaceAction
from app.core.celery import QueueName
from app.core.errors import Conflict, NotFound, PermissionDenied
from app.core.jobs import Jobs
from app.core.rate_limit import Limit, RateLimiter
from app.core.security import Actor
from app.integrations.storage import Storage
from app.modules.files.models import File
from app.modules.files.schemas import CreateFileRequest, FileUpload, SignedPart, StorageUsage
from app.modules.files.service import PREVIEW_TASK, FileService
from app.modules.pages.service import FileAccess, PageAccess
from app.modules.workspaces.service import WorkspaceAccess

# Pasting a document with many images is normal.
UPLOADS = Limit("file_upload", ((200, 60), (3000, 3600)))


class PageFiles:
    def __init__(
        self,
        session: AsyncSession,
        *,
        storage: Storage,
        limiter: RateLimiter,
        jobs: Jobs,
        max_bytes: int,
    ) -> None:
        self._session = session
        self._files = FileService(session, storage)
        self._workspaces = WorkspaceAccess(session)
        self._jobs = jobs
        self._file_access = FileAccess(session)
        self._page_access = PageAccess(session)
        self._limiter = limiter
        self._max_bytes = max_bytes

    async def start(self, actor: Actor, body: CreateFileRequest) -> FileUpload:
        grant = await self._page_access.authorize(actor, body.page_id, PageAction.EDIT)
        await self._limiter.hit(UPLOADS, str(actor.user_id))
        return await self._files.start(
            body,
            workspace_id=grant.page.workspace_id,
            user_id=actor.user_id,
            max_bytes=self._max_bytes,
        )

    async def sign_parts(
        self, actor: Actor, file_id: uuid.UUID, numbers: list[int]
    ) -> list[SignedPart]:
        return await self._files.sign_parts(await self._get_own(actor, file_id), numbers)

    async def complete(self, actor: Actor, file_id: uuid.UUID, declared_type: str) -> File:
        await self._get_own(actor, file_id)
        file = await self._files.complete(file_id, declared_type)
        if self._files.wants_preview(file):
            self._jobs.enqueue(self._session, PREVIEW_TASK, str(file.id), queue=QueueName.FILES)
        return file

    async def get(self, actor: Actor, file_id: uuid.UUID) -> File:
        return await self._file_access.authorize(actor, file_id)

    async def sign_download(self, actor: Actor, file_id: uuid.UUID, *, as_download: bool) -> str:
        file = await self._file_access.authorize(actor, file_id)
        if file.completed_at is None:
            raise Conflict("This file is still being uploaded.", code="upload_incomplete")
        return await self._files.sign_download(file, as_download=as_download)

    async def sign_preview(self, actor: Actor, file_id: uuid.UUID) -> str:
        file = await self._file_access.authorize(actor, file_id)
        if not file.has_preview:
            raise NotFound("This file has no preview.")
        return await self._files.sign_preview(file)

    async def usage(self, actor: Actor, workspace_id: uuid.UUID) -> StorageUsage:
        """For those who manage the workspace: what the files of all its pages take up."""
        await self._workspaces.authorize(actor, workspace_id, WorkspaceAction.UPDATE)
        return await self._files.usage(workspace_id)

    async def delete(self, actor: Actor, file_id: uuid.UUID) -> None:
        """For whoever uploaded it, and for those who can edit the page it was uploaded on."""
        file = await self._file_access.authorize(actor, file_id)
        if file.uploaded_by != actor.user_id:
            if file.page_id is None:
                raise PermissionDenied("Only the person who uploaded this file can delete it.")
            await self._page_access.authorize(actor, file.page_id, PageAction.EDIT)
        await self._files.delete(file)

    async def _get_own(self, actor: Actor, file_id: uuid.UUID) -> File:
        file = await self._file_access.authorize(actor, file_id)
        if file.uploaded_by != actor.user_id:
            raise PermissionDenied("Only the person who uploads this file can do this.")
        return file
