import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    LargeBinary,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.core.ids import new_id
from app.modules.users.models import User

MAX_REVISION_NAME = 100


class Document(Base):
    """The content of a page (ADR-0004). It exists once somebody has opened the page."""

    __tablename__ = "documents"

    page_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("pages.id", ondelete="CASCADE"), primary_key=True
    )
    # A Yjs update with everything up to the last compaction. Newer edits are in DocumentUpdate.
    state: Mapped[bytes] = mapped_column(LargeBinary)
    # The same content as ProseMirror JSON, for readers that do not speak Yjs.
    snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    snapshot_at: Mapped[datetime | None]


class DocumentUpdate(Base):
    """One edit, or several made within a moment. Compaction moves them into `Document.state`."""

    __tablename__ = "document_updates"
    __table_args__ = (Index("ix_document_updates_page_id", "page_id", "id"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    page_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.page_id", ondelete="CASCADE"))
    data: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class DocumentReference(Base):
    """What the content of a page points to. Derived from the snapshot."""

    __tablename__ = "document_references"
    __table_args__ = (
        CheckConstraint("target_type IN ('page', 'user', 'file')", name="target_type"),
        Index("ix_document_references_target", "target_type", "target_id"),
    )

    page_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.page_id", ondelete="CASCADE"), primary_key=True
    )
    target_type: Mapped[str] = mapped_column(primary_key=True)
    # No foreign key: the target can be gone while the content still mentions it.
    target_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)


class Revision(Base):
    """The content of a page at one moment. Named revisions are kept, others are thinned out."""

    __tablename__ = "page_revisions"
    __table_args__ = (
        CheckConstraint(f"char_length(name) BETWEEN 1 AND {MAX_REVISION_NAME}", name="name"),
        Index("ix_page_revisions_page", "page_id", "created_at"),
        Index("ix_page_revisions_created_by", "created_by"),
        Index("ix_page_revisions_file_ids", "file_ids", postgresql_using="gin"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    page_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.page_id", ondelete="CASCADE"))
    # A Yjs update with all of the content.
    state: Mapped[bytes] = mapped_column(LargeBinary)
    # Tells whether the content changed since, without loading it.
    state_vector: Mapped[bytes] = mapped_column(LargeBinary)
    title: Mapped[str]
    name: Mapped[str | None]
    # The files it shows, which are kept while it exists.
    file_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(Uuid()), server_default="{}")
    # Who saved it by name, or who had edited the page last.
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    author: Mapped[User | None] = relationship(lazy="raise")
