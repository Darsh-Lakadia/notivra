"""Storing the content of pages. Whoever calls this has checked the access (see pages)."""

import uuid
from collections.abc import Mapping
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.realtime import Realtime
from app.modules.documents.content import (
    find_references,
    load_document,
    new_state,
    replace_title,
    to_prosemirror,
)
from app.modules.documents.repository import DocumentRepository, StoredDocument

# Merge the stored edits once a page has this many of them, or this many bytes.
COMPACT_ROWS = 500
COMPACT_BYTES = 1024 * 1024
DERIVE_TASK = "documents.derive"


class DocumentService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._documents = DocumentRepository(session)

    async def load(self, page_id: uuid.UUID) -> StoredDocument | None:
        return await self._documents.load(page_id)

    async def create(self, page_id: uuid.UUID, title: str) -> None:
        await self._documents.create(page_id, new_state(title))

    async def append(self, updates: Mapping[uuid.UUID, bytes]) -> set[uuid.UUID]:
        """Return the pages that still exist."""
        return await self._documents.append(updates)

    async def set_title(self, realtime: Realtime, page_id: uuid.UUID, title: str) -> None:
        """The title is part of the content, so that people can type in it together."""
        stored = await self._documents.load(page_id)
        if stored is None:
            # It gets the title of the page when somebody opens it for the first time.
            return
        update = replace_title(load_document(stored.state, stored.updates), title)
        if update is not None:
            await self._documents.append({page_id: update})
            realtime.document_changed(self._session, page_id, update)

    async def copy(self, pages: Mapping[uuid.UUID, uuid.UUID]) -> None:
        """Copy the content of pages (keys) to new pages (values)."""
        await self._documents.copy(pages)

    async def derive(self, page_id: uuid.UUID, *, compact: bool = False) -> None:
        """Bring everything up to date that is calculated from the content."""
        # First, so that two runs cannot overwrite each other's result with an older one.
        document = await self._documents.lock(page_id)
        stored = await self._documents.load(page_id)
        if document is None or stored is None:
            return
        content = load_document(stored.state, stored.updates)
        document.snapshot = to_prosemirror(content)
        document.snapshot_at = datetime.now(UTC)
        await self._documents.set_references(page_id, find_references(document.snapshot))
        size = sum(map(len, stored.updates))
        if compact or len(stored.updates) >= COMPACT_ROWS or size >= COMPACT_BYTES:
            document.state = content.get_update()
            # Only those that were read: more may have arrived since.
            await self._documents.delete_updates(stored.update_ids)
