"""Uploading files and handing them out. Who may do what is up to the caller."""

import asyncio
import math
import uuid
from datetime import UTC, datetime, timedelta

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict, ValidationFailed
from app.integrations.storage import Storage
from app.modules.files.content_types import (
    DOWNLOAD_ONLY,
    START_LENGTH,
    is_playable,
    is_safe_inline,
    recognize,
)
from app.modules.files.models import File
from app.modules.files.previews import PREVIEW_TYPE, PreviewFailed, can_preview, make_preview
from app.modules.files.repository import FileRepository
from app.modules.files.schemas import (
    CreateFileRequest,
    FileUpload,
    LargeFile,
    SignedPart,
    StorageKind,
    StorageUsage,
    UploadInParts,
)

logger = structlog.stdlib.get_logger(__name__)

# Files up to this size are sent in one piece.
PART_SIZE = 16 * 1024**2
MAX_PARTS = 10_000
# How long an address for downloading works.
DOWNLOAD_SECONDS = 15 * 60
# A player keeps using the address while it plays.
PLAYBACK_SECONDS = 6 * 3600
# Uploads that were not completed by then are given up.
UPLOAD_EXPIRY = timedelta(days=2)
# Files nothing shows are deleted after this long. An upload is in no page's content for a moment,
# and somebody may undo removing a file.
UNUSED_EXPIRY = timedelta(days=7)
LARGEST_FILES = 20
PREVIEW_TASK = "files.make_preview"


class FileService:
    def __init__(self, session: AsyncSession, storage: Storage) -> None:
        self._session = session
        self._files = FileRepository(session)
        self._storage = storage

    async def find(self, file_id: uuid.UUID) -> File | None:
        return await self._files.get(file_id)

    # --- Uploading ---

    async def start(
        self,
        body: CreateFileRequest,
        *,
        workspace_id: uuid.UUID,
        user_id: uuid.UUID,
        max_bytes: int,
    ) -> FileUpload:
        """Also continues an upload that was interrupted, when it is called again."""
        if body.size_bytes > max_bytes:
            raise ValidationFailed(
                f"Files can have at most {max_bytes // 1024**2:,} MB.", code="file_too_large"
            )
        file = await self._files.get(body.id, lock=True)
        if file is None:
            file = File(
                id=body.id,
                workspace_id=workspace_id,
                page_id=body.page_id,
                uploaded_by=user_id,
                name=body.name.replace("\x00", ""),
                size_bytes=body.size_bytes,
            )
            if body.size_bytes > PART_SIZE:
                file.upload_id = await self._storage.start_parts(file.key)
            self._files.add(file)
            await self._session.flush()
        elif (file.uploaded_by, file.page_id, file.size_bytes) != (
            user_id,
            body.page_id,
            body.size_bytes,
        ):
            raise Conflict("A file with this ID exists already.", code="id_taken")
        if file.completed_at is not None:
            return FileUpload(url=None, parts=None)
        if file.upload_id is None:
            url = await self._storage.sign_upload(file.key, file.size_bytes)
            return FileUpload(url=url, parts=None)
        received = await self._storage.list_parts(file.key, file.upload_id)
        return FileUpload(
            url=None,
            parts=UploadInParts(
                part_size=_part_size(file.size_bytes), received=[part.number for part in received]
            ),
        )

    async def sign_parts(self, file: File, numbers: list[int]) -> list[SignedPart]:
        if file.upload_id is None or file.completed_at is not None:
            raise Conflict("This file is not being uploaded in parts.", code="not_in_parts")
        if max(numbers) > math.ceil(file.size_bytes / _part_size(file.size_bytes)):
            raise ValidationFailed("The file does not have that many parts.")
        return [
            SignedPart(
                number=number, url=await self._storage.sign_part(file.key, file.upload_id, number)
            )
            for number in numbers
        ]

    async def complete(self, file_id: uuid.UUID, declared_type: str) -> File:
        """Check what arrived, and make it available."""
        file = await self._files.get(file_id, lock=True)
        if file is None:
            raise Conflict("This upload was cancelled.", code="upload_cancelled")
        if file.completed_at is not None:
            return file
        if file.upload_id is not None and await self._storage.get_size(file.key) is None:
            parts = await self._storage.list_parts(file.key, file.upload_id)
            if sum(part.size for part in parts) != file.size_bytes:
                raise Conflict("Some parts of the file are missing.", code="upload_incomplete")
            await self._storage.join_parts(file.key, file.upload_id, parts)
        if await self._storage.get_size(file.key) != file.size_bytes:
            raise Conflict("The file has not arrived yet.", code="upload_incomplete")
        start = await self._storage.read_start(file.key, START_LENGTH)
        content_type = recognize(start, declared_type)
        if content_type is None:
            await self._storage.delete(file.key)
            raise ValidationFailed(
                "The content of this file does not match its type.", code="file_type_mismatch"
            )
        file.content_type = content_type
        file.completed_at = datetime.now(UTC)
        file.upload_id = None
        return file

    # --- Using ---

    async def sign_download(self, file: File, *, as_download: bool) -> str:
        content_type = file.content_type or DOWNLOAD_ONLY
        return await self._storage.sign_download(
            file.key,
            name=file.name,
            content_type=content_type,
            inline=not as_download and is_safe_inline(content_type),
            seconds=PLAYBACK_SECONDS if is_playable(content_type) else DOWNLOAD_SECONDS,
        )

    async def sign_preview(self, file: File) -> str:
        return await self._storage.sign_download(
            file.preview_key,
            name=f"{file.name}.webp",
            content_type=PREVIEW_TYPE,
            inline=True,
            seconds=DOWNLOAD_SECONDS,
        )

    def wants_preview(self, file: File) -> bool:
        return not file.has_preview and can_preview(file.content_type, file.size_bytes)

    async def make_preview(self, file_id: uuid.UUID) -> bool:
        """In a worker. False when the file cannot have one."""
        file = await self._files.get(file_id)
        if file is None or file.content_type is None or not self.wants_preview(file):
            return False
        data = await self._storage.read(file.key)
        try:
            preview = await asyncio.to_thread(make_preview, data, file.content_type)
        except PreviewFailed as exc:
            logger.info("preview_failed", file_id=str(file_id), reason=str(exc))
            return False
        await self._storage.write(file.preview_key, preview, PREVIEW_TYPE)
        file.has_preview = True
        return True

    async def usage(self, workspace_id: uuid.UUID) -> StorageUsage:
        kinds = [
            StorageKind.model_validate({"kind": kind, "count": count, "size_bytes": size})
            for kind, count, size in await self._files.usage(workspace_id)
        ]
        largest = await self._files.largest(workspace_id, LARGEST_FILES)
        return StorageUsage(
            count=sum(kind.count for kind in kinds),
            size_bytes=sum(kind.size_bytes for kind in kinds),
            by_kind=kinds,
            largest=[LargeFile.model_validate(file, from_attributes=True) for file in largest],
        )

    async def delete(self, file: File) -> None:
        """The content goes first: without the row, nothing would remember to delete it."""
        if file.upload_id is not None:
            await self._storage.discard_parts(file.key, file.upload_id)
        if file.has_preview:
            await self._storage.delete(file.preview_key)
        await self._storage.delete(file.key)
        await self._files.delete(file)

    async def delete_unused(self, limit: int) -> int:
        """Files no page, no version of a page and no icon or cover shows any more."""
        files = await self._files.list_unused(datetime.now(UTC) - UNUSED_EXPIRY, limit)
        for file in files:
            await self.delete(file)
        return len(files)

    async def delete_unfinished(self, limit: int) -> int:
        files = await self._files.list_unfinished(datetime.now(UTC) - UPLOAD_EXPIRY, limit)
        for file in files:
            await self.delete(file)
        return len(files)


def _part_size(size: int) -> int:
    return max(PART_SIZE, math.ceil(size / MAX_PARTS))
