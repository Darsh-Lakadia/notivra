import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

KINDS = ("export", "import")
STATUSES = ("queued", "running", "done", "failed")
# Formats of exports, and of imported files.
FORMATS = ("pdf", "docx", "markdown", "html", "json")


class Job(Base):
    """An export or import, for the person who started it."""

    __tablename__ = "jobs"
    __table_args__ = (
        CheckConstraint(f"kind IN {KINDS!r}", name="kind"),
        CheckConstraint(f"status IN {STATUSES!r}", name="status"),
        CheckConstraint(f"format IN {FORMATS!r}", name="format"),
        Index("ix_jobs_user_id", "user_id", "created_at"),
        Index("ix_jobs_finished_at", "finished_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # The page that is exported, or that an import fills. Gone with the page.
    page_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("pages.id", ondelete="SET NULL"))
    kind: Mapped[str]
    format: Mapped[str]
    status: Mapped[str] = mapped_column(server_default="queued")
    # What the job was asked to do: see the service.
    params: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    # The exported file: its name for the download, and its size.
    result_name: Mapped[str | None]
    result_type: Mapped[str | None]
    result_size: Mapped[int | None] = mapped_column(BigInteger)
    # What the user should know: why it failed, or what an import left out.
    error: Mapped[str | None]
    warnings: Mapped[list[str]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]

    @property
    def result_key(self) -> str:
        return f"exports/{self.id}/result"
