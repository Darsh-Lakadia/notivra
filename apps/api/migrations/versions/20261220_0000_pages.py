"""Pages, their permissions, favorites and visits.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-20
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    # Page paths are arrays instead: an index on ltree fails from about 50 levels.
    op.execute("DROP EXTENSION IF EXISTS ltree")
    op.create_table(
        "pages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("parent_id", sa.Uuid(), nullable=True),
        sa.Column("path", postgresql.ARRAY(sa.Uuid()), nullable=False),
        sa.Column("position", sa.Text(collation="C"), nullable=False),
        sa.Column("title", sa.Text(), server_default="", nullable=False),
        sa.Column("icon", sa.Text(), nullable=True),
        sa.Column(
            "inherit_permissions", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("trash_root_id", sa.Uuid(), nullable=True),
        sa.CheckConstraint(
            "(deleted_at IS NULL) = (trash_root_id IS NULL)", name=op.f("ck_pages_trash")
        ),
        sa.CheckConstraint("char_length(title) <= 2000", name=op.f("ck_pages_title")),
        sa.CheckConstraint("path[cardinality(path)] = id", name=op.f("ck_pages_path")),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name="fk_pages_created_by_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"], ["pages.id"], name="fk_pages_parent_id_pages", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name="fk_pages_workspace_id_workspaces",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_pages"),
    )
    op.create_index(
        "ix_pages_archive",
        "pages",
        ["workspace_id", "archived_at"],
        unique=False,
        postgresql_where=sa.text("archived_at IS NOT NULL"),
    )
    op.create_index(
        "ix_pages_children", "pages", ["workspace_id", "parent_id", "position", "id"], unique=False
    )
    op.create_index("ix_pages_parent_id", "pages", ["parent_id"], unique=False)
    op.create_index("ix_pages_path", "pages", ["path"], unique=False, postgresql_using="gin")
    op.create_index(
        "ix_pages_trash",
        "pages",
        ["workspace_id", "deleted_at"],
        unique=False,
        postgresql_where=sa.text("trash_root_id = id"),
    )
    op.create_index(
        "ix_pages_trash_root_id",
        "pages",
        ["trash_root_id"],
        unique=False,
        postgresql_where=sa.text("trash_root_id IS NOT NULL"),
    )
    op.create_table(
        "favorites",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("page_id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Text(collation="C"), nullable=False),
        sa.ForeignKeyConstraint(
            ["page_id"], ["pages.id"], name="fk_favorites_page_id_pages", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "user_id"],
            ["workspace_members.workspace_id", "workspace_members.user_id"],
            name="fk_favorites_workspace_id_workspace_members",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", "page_id", name="pk_favorites"),
    )
    op.create_index(
        "ix_favorites_list", "favorites", ["workspace_id", "user_id", "position"], unique=False
    )
    op.create_index("ix_favorites_page_id", "favorites", ["page_id"], unique=False)
    op.create_table(
        "page_permissions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("page_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("access_level", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "access_level IN ('can_view', 'can_comment', 'can_edit', 'full_access')",
            name=op.f("ck_page_permissions_access_level"),
        ),
        sa.ForeignKeyConstraint(
            ["page_id"],
            ["pages.id"],
            name="fk_page_permissions_page_id_pages",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "user_id"],
            ["workspace_members.workspace_id", "workspace_members.user_id"],
            name="fk_page_permissions_workspace_id_workspace_members",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name="fk_page_permissions_workspace_id_workspaces",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_page_permissions"),
        sa.UniqueConstraint(
            "page_id",
            "user_id",
            name="uq_page_permissions_page_id_user_id",
            postgresql_nulls_not_distinct=True,
        ),
    )
    op.create_index(
        "ix_page_permissions_member", "page_permissions", ["workspace_id", "user_id"], unique=False
    )
    op.create_table(
        "page_visits",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("page_id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column(
            "visited_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["page_id"], ["pages.id"], name="fk_page_visits_page_id_pages", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "user_id"],
            ["workspace_members.workspace_id", "workspace_members.user_id"],
            name="fk_page_visits_workspace_id_workspace_members",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", "page_id", name="pk_page_visits"),
    )
    op.create_index(
        "ix_page_visits_list",
        "page_visits",
        ["workspace_id", "user_id", "visited_at"],
        unique=False,
    )
    op.create_index("ix_page_visits_page_id", "page_visits", ["page_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_page_visits_page_id", table_name="page_visits")
    op.drop_index("ix_page_visits_list", table_name="page_visits")
    op.drop_table("page_visits")
    op.drop_index("ix_page_permissions_member", table_name="page_permissions")
    op.drop_table("page_permissions")
    op.drop_index("ix_favorites_page_id", table_name="favorites")
    op.drop_index("ix_favorites_list", table_name="favorites")
    op.drop_table("favorites")
    op.drop_index(
        "ix_pages_trash_root_id",
        table_name="pages",
        postgresql_where=sa.text("trash_root_id IS NOT NULL"),
    )
    op.drop_index(
        "ix_pages_trash", table_name="pages", postgresql_where=sa.text("trash_root_id = id")
    )
    op.drop_index("ix_pages_path", table_name="pages", postgresql_using="gin")
    op.drop_index("ix_pages_parent_id", table_name="pages")
    op.drop_index("ix_pages_children", table_name="pages")
    op.drop_index(
        "ix_pages_archive", table_name="pages", postgresql_where=sa.text("archived_at IS NOT NULL")
    )
    op.drop_table("pages")
    op.execute("CREATE EXTENSION IF NOT EXISTS ltree WITH SCHEMA public")
