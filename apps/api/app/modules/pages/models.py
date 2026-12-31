import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    LargeBinary,
    SmallInteger,
    Text,
    UniqueConstraint,
    Uuid,
    false,
    func,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.core.ids import new_id
from app.modules.users.models import User

MAX_TITLE = 2000

# Sorted byte by byte, as fractional keys need it.
_POSITION = Text(collation="C")


def _of_member() -> ForeignKeyConstraint:
    """Rows about one person disappear when they leave the workspace."""
    return ForeignKeyConstraint(
        ["workspace_id", "user_id"],
        ["workspace_members.workspace_id", "workspace_members.user_id"],
        ondelete="CASCADE",
    )


class Page(Base):
    __tablename__ = "pages"
    __table_args__ = (
        CheckConstraint(f"char_length(title) <= {MAX_TITLE}", name="title"),
        CheckConstraint("path[cardinality(path)] = id", name="path"),
        CheckConstraint("icon IS NULL OR icon_file_id IS NULL", name="icon"),
        CheckConstraint("cover_preset IS NULL OR cover_file_id IS NULL", name="cover"),
        CheckConstraint("cover_position BETWEEN 0 AND 100", name="cover_position"),
        CheckConstraint("(deleted_at IS NULL) = (trash_root_id IS NULL)", name="trash"),
        CheckConstraint("kind IN ('page', 'database', 'row')", name="kind"),
        # The rows of a database are the pages right below it.
        CheckConstraint("kind <> 'row' OR parent_id IS NOT NULL", name="row_parent"),
        Index("ix_pages_children", "workspace_id", "parent_id", "position", "id"),
        Index("ix_pages_parent_id", "parent_id"),
        Index("ix_pages_path", "path", postgresql_using="gin"),
        Index(
            "ix_pages_trash",
            "workspace_id",
            "deleted_at",
            postgresql_where=text("trash_root_id = id"),
        ),
        Index(
            "ix_pages_trash_root_id",
            "trash_root_id",
            postgresql_where=text("trash_root_id IS NOT NULL"),
        ),
        Index(
            "ix_pages_archive",
            "workspace_id",
            "archived_at",
            postgresql_where=text("archived_at IS NOT NULL"),
        ),
        Index(
            "ix_pages_icon_file_id",
            "icon_file_id",
            postgresql_where=text("icon_file_id IS NOT NULL"),
        ),
        Index(
            "ix_pages_cover_file_id",
            "cover_file_id",
            postgresql_where=text("cover_file_id IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"))
    # NULL at the top of the workspace.
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("pages.id", ondelete="CASCADE"))
    # The IDs of all pages above, from the top, and the page's own ID.
    path: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(Uuid()))
    # Among the pages with the same parent. See app/core/ordering.py.
    position: Mapped[str] = mapped_column(_POSITION)
    # A database is a page with properties and views; its rows are pages below it (ADR-0007).
    kind: Mapped[str] = mapped_column(server_default="page")
    title: Mapped[str] = mapped_column(server_default="")
    # Either an emoji or an uploaded image.
    icon: Mapped[str | None]
    icon_file_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("files.id", ondelete="SET NULL")
    )
    # Either one of the app's own covers, by its name, or an uploaded image.
    cover_preset: Mapped[str | None]
    cover_file_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("files.id", ondelete="SET NULL")
    )
    # Which part of a tall image shows, in percent from its top.
    cover_position: Mapped[int] = mapped_column(SmallInteger, server_default="50")
    full_width: Mapped[bool] = mapped_column(server_default=false())
    # Nobody can change the title or the content until somebody unlocks the page.
    is_locked: Mapped[bool] = mapped_column(server_default=false())
    # False: only the people this page is shared with have access, whatever applies above it.
    inherit_permissions: Mapped[bool] = mapped_column(server_default=true())
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # The title, the icon and the content count, but not the place of the page.
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    archived_at: Mapped[datetime | None]
    deleted_at: Mapped[datetime | None]
    # The page that was deleted. All pages below it went to the trash with it.
    trash_root_id: Mapped[uuid.UUID | None]

    creator: Mapped[User | None] = relationship(lazy="raise", foreign_keys=created_by)
    editor: Mapped[User | None] = relationship(lazy="raise", foreign_keys=updated_by)


# Suggestions that forgive typos. Written here, because the operator class needs the column.
Index(
    "ix_pages_title_trgm",
    func.f_unaccent(func.lower(Page.title)).label("title_words"),
    postgresql_using="gin",
    postgresql_ops={"title_words": "gin_trgm_ops"},
)


class PagePermission(Base):
    """Access to a page and the pages below it, for one person or for all members."""

    __tablename__ = "page_permissions"
    __table_args__ = (
        CheckConstraint(
            "access_level IN ('can_view', 'can_comment', 'can_edit', 'full_access')",
            name="access_level",
        ),
        UniqueConstraint("page_id", "user_id", postgresql_nulls_not_distinct=True),
        Index("ix_page_permissions_member", "workspace_id", "user_id"),
        _of_member(),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"))
    page_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pages.id", ondelete="CASCADE"))
    # NULL stands for all members of the workspace. Guests are not included.
    user_id: Mapped[uuid.UUID | None]
    access_level: Mapped[str]


class ShareLink(Base):
    """A page that anyone with the link can read, without an account. Only its hash is kept."""

    __tablename__ = "share_links"
    __table_args__ = (Index("ix_share_links_page", "page_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"))
    page_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pages.id", ondelete="CASCADE"))
    token_hash: Mapped[bytes] = mapped_column(LargeBinary, unique=True)
    # The pages below are shared too, except those that do not inherit access.
    include_subpages: Mapped[bool] = mapped_column(server_default="true")
    expires_at: Mapped[datetime | None]
    revoked_at: Mapped[datetime | None]
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Favorite(Base):
    __tablename__ = "favorites"
    __table_args__ = (
        Index("ix_favorites_list", "workspace_id", "user_id", "position"),
        Index("ix_favorites_page_id", "page_id"),
        _of_member(),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    page_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("pages.id", ondelete="CASCADE"), primary_key=True
    )
    workspace_id: Mapped[uuid.UUID]
    position: Mapped[str] = mapped_column(_POSITION)

    page: Mapped[Page] = relationship(lazy="raise")


class PageVisit(Base):
    __tablename__ = "page_visits"
    __table_args__ = (
        Index("ix_page_visits_list", "workspace_id", "user_id", "visited_at"),
        Index("ix_page_visits_page_id", "page_id"),
        _of_member(),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    page_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("pages.id", ondelete="CASCADE"), primary_key=True
    )
    workspace_id: Mapped[uuid.UUID]
    visited_at: Mapped[datetime] = mapped_column(server_default=func.now())

    page: Mapped[Page] = relationship(lazy="raise")
