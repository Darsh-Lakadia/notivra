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
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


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
