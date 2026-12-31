import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, cast

from sqlalchemy import (
    ColumnElement,
    LargeBinary,
    Uuid,
    column,
    delete,
    func,
    insert,
    select,
    table,
)
from sqlalchemy.dialects.postgresql import aggregate_order_by
from sqlalchemy.dialects.postgresql import insert as upsert
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload
from sqlalchemy.sql import Values, text, values

from app.core.pagination import PageParams, fetch_page
from app.modules.documents.content import Reference
from app.modules.documents.models import Document, DocumentReference, DocumentUpdate, Revision

# Only the column that is needed. This module does not know the pages module.
_pages = table("pages", column("id", Uuid), column("updated_by", Uuid))


@dataclass(frozen=True, slots=True)
class StoredDocument:
    state: bytes
    updates: Sequence[bytes]
    # The rows that the updates come from.
    update_ids: Sequence[int]


class DocumentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def lock(self, page_id: uuid.UUID) -> Document | None:
        """Edits can still be added meanwhile."""
        return await self._session.scalar(
            select(Document).where(Document.page_id == page_id).with_for_update(key_share=True)
        )

    async def load(self, page_id: uuid.UUID) -> StoredDocument | None:
        # One statement, so that a compaction cannot move edits between two reads.
        row = (
            await self._session.execute(
                select(
                    Document.state,
                    _collect(DocumentUpdate.data, page_id),
                    _collect(DocumentUpdate.id, page_id),
                ).where(Document.page_id == page_id)
            )
        ).one_or_none()
        return StoredDocument(row[0], row[1] or (), row[2] or ()) if row else None

    async def create(self, page_id: uuid.UUID, state: bytes) -> None:
        await self._session.execute(
            upsert(Document).values(page_id=page_id, state=state).on_conflict_do_nothing()
        )

    async def append(self, updates: Mapping[uuid.UUID, bytes]) -> set[uuid.UUID]:
        """Return the pages that still exist. The edits of others are dropped."""
        new = _rows(updates)
        rows = await self._session.scalars(
            insert(DocumentUpdate)
            .from_select(
                ["page_id", "data"],
                select(new.c.page_id, new.c.data).join(Document, Document.page_id == new.c.page_id),
            )
            .returning(DocumentUpdate.page_id)
        )
        return set(rows)

    async def delete_updates(self, ids: Sequence[int]) -> None:
        await self._session.execute(
            delete(DocumentUpdate)
            .where(DocumentUpdate.id.in_(ids))
            .execution_options(synchronize_session=False)
        )

    async def list_references(self, page_id: uuid.UUID, target_type: str) -> set[uuid.UUID]:
        rows = await self._session.scalars(
            select(DocumentReference.target_id).where(
                DocumentReference.page_id == page_id, DocumentReference.target_type == target_type
            )
        )
        return set(rows)

    async def set_references(self, page_id: uuid.UUID, references: Iterable[Reference]) -> None:
        await self._session.execute(
            delete(DocumentReference).where(DocumentReference.page_id == page_id)
        )
        rows = [
            {"page_id": page_id, "target_type": target_type, "target_id": target_id}
            for target_type, target_id in references
        ]
        if rows:
            await self._session.execute(insert(DocumentReference), rows)

    async def copy(self, pages: Mapping[uuid.UUID, uuid.UUID]) -> None:
        """Copy the content of pages (keys) to new pages (values)."""
        pairs = values(column("source", Uuid), column("target", Uuid), name="pairs").data(
            list(pages.items())
        )
        for model, columns in (
            (Document, (Document.state, Document.snapshot, Document.snapshot_at)),
            (DocumentUpdate, (DocumentUpdate.data,)),
            (DocumentReference, (DocumentReference.target_type, DocumentReference.target_id)),
        ):
            source = select(pairs.c.target, *columns).join(pairs, model.page_id == pairs.c.source)
            if model is DocumentUpdate:
                source = source.order_by(DocumentUpdate.id)
            await self._session.execute(
                insert(model).from_select(["page_id", *(item.key for item in columns)], source)
            )

    # --- Revisions ---

    def add_revision(self, revision: Revision) -> None:
        self._session.add(revision)

    async def get_revision(self, revision_id: uuid.UUID) -> Revision | None:
        return await self._session.get(Revision, revision_id, options=[joinedload(Revision.author)])

    async def get_latest_revision(self, page_id: uuid.UUID) -> Revision | None:
        return await self._session.scalar(
            select(Revision)
            .where(Revision.page_id == page_id)
            .order_by(Revision.created_at.desc())
            .limit(1)
        )

    async def get_last_editor(self, page_id: uuid.UUID) -> uuid.UUID | None:
        editor: uuid.UUID | None = await self._session.scalar(
            select(_pages.c.updated_by).where(_pages.c.id == page_id)
        )
        return editor

    async def list_revisions(
        self, page_id: uuid.UUID, params: PageParams
    ) -> tuple[list[Revision], str | None]:
        return await fetch_page(
            self._session,
            select(Revision)
            .where(Revision.page_id == page_id)
            .options(joinedload(Revision.author)),
            keys=[Revision.created_at, Revision.id],
            params=params,
            descending=True,
        )

    async def thin_revisions(self, now: datetime) -> int:
        """Keep every revision of the last day, one per hour for a week and one per day for a
        month. Named revisions stay."""
        deleted = 0
        day = timedelta(days=1)
        for unit, newer, older in (("hour", day, 7 * day), ("day", 7 * day, 30 * day)):
            result = await self._session.execute(
                text(
                    """
                    DELETE FROM page_revisions WHERE id IN (
                        SELECT id FROM (
                            SELECT id, row_number() OVER (
                                PARTITION BY page_id, date_trunc(:unit, created_at)
                                ORDER BY created_at DESC
                            ) AS rank
                            FROM page_revisions
                            WHERE name IS NULL
                              AND created_at < CAST(:now AS timestamptz) - CAST(:newer AS interval)
                              AND created_at >= CAST(:now AS timestamptz) - CAST(:older AS interval)
                        ) AS ranked WHERE rank > 1
                    )
                    """
                ),
                {"unit": unit, "now": now, "newer": newer, "older": older},
            )
            deleted += cast("CursorResult[Any]", result).rowcount
        result = await self._session.execute(
            delete(Revision).where(
                Revision.name.is_(None), Revision.created_at < now - timedelta(days=30)
            )
        )
        return deleted + cast("CursorResult[Any]", result).rowcount

    async def list_edited(self, before: datetime) -> Sequence[uuid.UUID]:
        """Pages with edits from before this moment that were not compacted."""
        result = await self._session.scalars(
            select(DocumentUpdate.page_id).where(DocumentUpdate.created_at < before).distinct()
        )
        return result.all()


def _collect(item: Any, page_id: uuid.UUID) -> ColumnElement[Any]:
    return (
        select(func.array_agg(aggregate_order_by(item, DocumentUpdate.id)))
        .where(DocumentUpdate.page_id == page_id)
        .scalar_subquery()
    )


def _rows(updates: Mapping[uuid.UUID, bytes]) -> Values:
    return values(column("page_id", Uuid), column("data", LargeBinary), name="new").data(
        list(updates.items())
    )
