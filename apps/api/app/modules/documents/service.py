"""Storing the content of pages. Whoever calls this has checked the access (see pages)."""

import uuid
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

from pycrdt import Doc
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ids import new_id
from app.core.pagination import PageParams
from app.core.realtime import Realtime
from app.modules.documents.content import (
    find_references,
    from_prosemirror,
    load_document,
    new_state,
    read_title,
    replace_content,
    replace_title,
    to_prosemirror,
)
from app.modules.documents.models import Revision
from app.modules.documents.repository import DocumentRepository, StoredDocument
from app.modules.search.service import SearchIndex
from app.modules.search.text import blocks_of

# Merge the stored edits once a page has this many of them, or this many bytes.
COMPACT_ROWS = 500
COMPACT_BYTES = 1024 * 1024
DERIVE_TASK = "documents.derive"
# Run by the pages module, which knows who may open the page.
MENTIONS_TASK = "pages.notify_mentions"
# While somebody keeps writing, one automatic revision per this time.
REVISION_INTERVAL = timedelta(minutes=10)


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

    async def derive(self, page_id: uuid.UUID, *, compact: bool = False) -> set[uuid.UUID]:
        """Bring everything up to date that is calculated from the content. Returns the people
        that the content mentions now and did not before."""
        # First, so that two runs cannot overwrite each other's result with an older one.
        document = await self._documents.lock(page_id)
        stored = await self._documents.load(page_id)
        if document is None or stored is None:
            return set()
        content = load_document(stored.state, stored.updates)
        document.snapshot = to_prosemirror(content)
        document.snapshot_at = datetime.now(UTC)
        references = find_references(document.snapshot)
        mentioned_before = await self._documents.list_references(page_id, "user")
        await self._documents.set_references(page_id, references)
        await SearchIndex(self._session).index(page_id, blocks_of(document.snapshot))
        await self._keep_revision(page_id, content)
        size = sum(map(len, stored.updates))
        if compact or len(stored.updates) >= COMPACT_ROWS or size >= COMPACT_BYTES:
            document.state = content.get_update()
            # Only those that were read: more may have arrived since.
            await self._documents.delete_updates(stored.update_ids)
        return {target for kind, target in references if kind == "user"} - mentioned_before

    async def read(self, page_id: uuid.UUID) -> dict[str, Any] | None:
        """The content as it is now, as ProseMirror JSON. None when nobody has opened the page."""
        stored = await self._documents.load(page_id)
        return (
            None if stored is None else to_prosemirror(load_document(stored.state, stored.updates))
        )

    async def write(
        self,
        realtime: Realtime,
        page_id: uuid.UUID,
        *,
        title: str,
        content: dict[str, Any],
        written_by: uuid.UUID,
    ) -> None:
        """Replace the title and content, as an import does. What was there before is kept as a
        revision, so that it can be brought back."""
        source = from_prosemirror(title, content)
        await self._documents.lock(page_id)
        stored = await self._documents.load(page_id)
        if stored is None:
            await self._documents.create(page_id, source.get_update())
            return
        current = load_document(stored.state, stored.updates)
        self._add_revision(page_id, current, name=None, created_by=written_by)
        update = replace_content(load_document(stored.state, stored.updates), source)
        if update is not None:
            await self._documents.append({page_id: update})
            realtime.document_changed(self._session, page_id, update)

    # --- Revisions ---

    async def save_revision(
        self, page_id: uuid.UUID, *, name: str | None, created_by: uuid.UUID | None
    ) -> Revision | None:
        """None when the page has no content yet."""
        stored = await self._documents.load(page_id)
        if stored is None:
            return None
        revision = self._add_revision(
            page_id, load_document(stored.state, stored.updates), name=name, created_by=created_by
        )
        await self._session.flush()
        # For the response, which shows who saved it.
        await self._session.refresh(revision, ["author"])
        return revision

    async def get_revision(self, revision_id: uuid.UUID) -> Revision | None:
        return await self._documents.get_revision(revision_id)

    async def list_revisions(
        self, page_id: uuid.UUID, params: PageParams
    ) -> tuple[list[Revision], str | None]:
        return await self._documents.list_revisions(page_id, params)

    def read_revision(self, revision: Revision) -> dict[str, Any]:
        return to_prosemirror(load_document(revision.state))

    async def restore(
        self, realtime: Realtime, revision: Revision, *, restored_by: uuid.UUID
    ) -> str | None:
        """Make the page look like the revision again. Returns the title it gets, if any.

        The content from before is kept as a revision too, so that this can be undone.
        """
        await self._documents.lock(revision.page_id)
        stored = await self._documents.load(revision.page_id)
        if stored is None:
            return None
        current = load_document(stored.state, stored.updates)
        update = replace_content(current, load_document(revision.state))
        if update is None:
            return None
        self._add_revision(
            revision.page_id,
            load_document(stored.state, stored.updates),
            name=None,
            created_by=restored_by,
        )
        await self._documents.append({revision.page_id: update})
        realtime.document_changed(self._session, revision.page_id, update)
        return read_title(current)

    async def thin_revisions(self) -> int:
        return await self._documents.thin_revisions(datetime.now(UTC))

    async def _keep_revision(self, page_id: uuid.UUID, content: Doc[Any]) -> None:
        latest = await self._documents.get_latest_revision(page_id)
        if latest is not None and (
            latest.created_at > datetime.now(UTC) - REVISION_INTERVAL
            or latest.state_vector == content.get_state()
        ):
            return
        editor = await self._documents.get_last_editor(page_id)
        self._add_revision(page_id, content, name=None, created_by=editor)

    def _add_revision(
        self,
        page_id: uuid.UUID,
        content: Doc[Any],
        *,
        name: str | None,
        created_by: uuid.UUID | None,
    ) -> Revision:
        files = {
            target_id
            for target_type, target_id in find_references(to_prosemirror(content))
            if target_type == "file"
        }
        revision = Revision(
            id=new_id(),
            page_id=page_id,
            state=content.get_update(),
            state_vector=content.get_state(),
            title=read_title(content),
            file_ids=sorted(files),
            name=name,
            created_by=created_by,
            created_at=datetime.now(UTC),
        )
        self._documents.add_revision(revision)
        return revision
