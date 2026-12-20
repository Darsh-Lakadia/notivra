import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, false, func, text
from sqlalchemy.dialects.postgresql import CITEXT
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.authz import AccessLevel
from app.core.db import Base
from app.core.ids import new_id
from app.modules.users.models import User

MAX_WORKSPACE_NAME = 100


class Workspace(Base):
    __tablename__ = "workspaces"
    __table_args__ = (
        CheckConstraint(f"char_length(name) BETWEEN 1 AND {MAX_WORKSPACE_NAME}", name="name"),
        CheckConstraint(
            "member_default_access IN ('can_view', 'can_comment', 'can_edit', 'full_access')",
            name="member_default_access",
        ),
        Index(
            "ix_workspaces_deleted_at",
            "deleted_at",
            postgresql_where=text("deleted_at IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    name: Mapped[str]
    icon: Mapped[str | None]
    is_personal: Mapped[bool] = mapped_column(server_default=false())
    member_default_access: Mapped[str] = mapped_column(server_default=AccessLevel.CAN_EDIT)
    members_can_invite: Mapped[bool] = mapped_column(server_default=false())
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    deleted_at: Mapped[datetime | None]


class WorkspaceMember(Base):
    __tablename__ = "workspace_members"
    __table_args__ = (
        CheckConstraint("role IN ('owner', 'admin', 'member', 'guest')", name="role"),
        Index("ix_workspace_members_user_id", "user_id"),
        Index(
            "uq_workspace_members_owner",
            "workspace_id",
            unique=True,
            postgresql_where=text("role = 'owner'"),
        ),
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    role: Mapped[str]
    joined_at: Mapped[datetime] = mapped_column(server_default=func.now())
    last_opened_at: Mapped[datetime | None]

    workspace: Mapped[Workspace] = relationship(lazy="raise")
    user: Mapped[User] = relationship(lazy="raise")


class WorkspaceInvitation(Base):
    """Addressed to an email address. Only the account that verified the address can accept it."""

    __tablename__ = "workspace_invitations"
    __table_args__ = (
        CheckConstraint("role IN ('admin', 'member', 'guest')", name="role"),
        Index(
            "uq_workspace_invitations_open",
            "workspace_id",
            "email",
            unique=True,
            postgresql_where=text("closed_at IS NULL"),
        ),
        Index("ix_workspace_invitations_email", "email"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"))
    email: Mapped[str] = mapped_column(CITEXT)
    role: Mapped[str]
    invited_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    expires_at: Mapped[datetime]
    # Set when it is accepted, declined, withdrawn or replaced. The audit log says which.
    closed_at: Mapped[datetime | None]

    workspace: Mapped[Workspace] = relationship(lazy="raise")
    inviter: Mapped[User | None] = relationship(lazy="raise")
