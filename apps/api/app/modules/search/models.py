import uuid
from datetime import datetime

from sqlalchemy import Computed, ForeignKey, Index, func
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

# Titles weigh more than the content. 'simple' does not stem: pages are in many languages.
_TSV = (
    "setweight(to_tsvector('simple', f_unaccent(coalesce(title, ''))), 'A') || "
    "setweight(to_tsvector('simple', f_unaccent(body)), 'B')"
)


class SearchChunk(Base):
    """A part of a page's words. Chunk 0 also has the title, so every page has one."""

    __tablename__ = "search_chunks"
    __table_args__ = (Index("ix_search_chunks_tsv", "tsv", postgresql_using="gin"),)

    page_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("pages.id", ondelete="CASCADE"), primary_key=True
    )
    chunk_no: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str | None]
    body: Mapped[str] = mapped_column(server_default="")
    tsv: Mapped[str] = mapped_column(TSVECTOR, Computed(_TSV, persisted=True))
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())
