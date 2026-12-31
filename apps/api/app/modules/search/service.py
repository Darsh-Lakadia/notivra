"""The search index: the words of every page, in chunks. Queries are in the pages module, which
knows who may read what."""

import uuid
from collections.abc import Mapping, Sequence

from sqlalchemy import Text, Uuid, column, delete, insert, select, table, text
from sqlalchemy.dialects.postgresql import insert as upsert
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.search.models import SearchChunk
from app.modules.search.text import chunks_of

_pages = table("pages", column("id", Uuid), column("title", Text))


class SearchIndex:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, page_id: uuid.UUID, title: str) -> None:
        """A new page, which can be found by its title before it has content."""
        await self.set_title(page_id, title)

    async def set_title(self, page_id: uuid.UUID, title: str) -> None:
        statement = upsert(SearchChunk).values(page_id=page_id, chunk_no=0, title=title, body="")
        await self._session.execute(
            statement.on_conflict_do_update(
                index_elements=[SearchChunk.page_id, SearchChunk.chunk_no],
                set_={"title": title, "updated_at": text("now()")},
            )
        )

    async def index(self, page_id: uuid.UUID, blocks: Sequence[str]) -> None:
        """Replaces the page's words with these."""
        title = await self._session.scalar(select(_pages.c.title).where(_pages.c.id == page_id))
        if title is None:
            return
        chunks = chunks_of(list(blocks)) or [""]
        await self._session.execute(delete(SearchChunk).where(SearchChunk.page_id == page_id))
        await self._session.execute(
            insert(SearchChunk),
            [
                {
                    "page_id": page_id,
                    "chunk_no": number,
                    "title": title if number == 0 else None,
                    "body": body,
                }
                for number, body in enumerate(chunks)
            ],
        )

    async def copy(self, pages: Mapping[uuid.UUID, uuid.UUID]) -> None:
        """The words of pages (keys) for their copies (values), with the copies' titles."""
        if not pages:
            return
        await self._session.execute(
            text(
                """
                INSERT INTO search_chunks (page_id, chunk_no, title, body)
                SELECT copies.id, chunk.chunk_no,
                       CASE WHEN chunk.chunk_no = 0 THEN page.title END, chunk.body
                FROM search_chunks AS chunk
                JOIN unnest(CAST(:sources AS uuid[]), CAST(:copies AS uuid[]))
                     AS copies (source, id) ON copies.source = chunk.page_id
                JOIN pages AS page ON page.id = copies.id
                ON CONFLICT (page_id, chunk_no) DO NOTHING
                """
            ),
            {"sources": list(pages), "copies": list(pages.values())},
        )
