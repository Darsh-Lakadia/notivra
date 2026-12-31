import uuid
from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

MAX_FILE_NAME = 255


class File(Base):
    """An uploaded file. The bytes are in the bucket, under a key made from the ID."""

    __tablename__ = "files"
    __table_args__ = (
        CheckConstraint(f"char_length(name) BETWEEN 1 AND {MAX_FILE_NAME}", name="name"),
        CheckConstraint("size_bytes > 0", name="size_bytes"),
        CheckConstraint("(completed_at IS NULL) = (content_type IS NULL)", name="completed"),
        Index("ix_files_workspace", "workspace_id", "created_at"),
        Index("ix_files_page_id", "page_id"),
        Index("ix_files_uploaded_by", "uploaded_by"),
        Index("ix_files_unfinished", "created_at", postgresql_where=text("completed_at IS NULL")),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    # The row outlives its workspace, its page and its owner, because the bytes do too. A job
    # deletes both together.
    workspace_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("workspaces.id", ondelete="SET NULL")
    )
    # Where it was uploaded. It may be used on other pages as well.
    page_id: Mapped[uuid.UUID | None] = mapped_column(
        # Pages refer to files as well, so one of the two constraints has to be added later.
        ForeignKey("pages.id", ondelete="SET NULL", name="fk_files_page_id_pages", use_alter=True)
    )
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    name: Mapped[str]
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    # What the file is served as, according to its content. NULL until the upload is complete.
    content_type: Mapped[str | None]
    # The bucket's ID of an upload in parts.
    upload_id: Mapped[str | None]
    # A smaller picture of it: of an image, or of the first page of a PDF.
    has_preview: Mapped[bool] = mapped_column(server_default="false")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    completed_at: Mapped[datetime | None]

    @property
    def key(self) -> str:
        return f"files/{self.id}/original"

    @property
    def preview_key(self) -> str:
        return f"files/{self.id}/preview.webp"
