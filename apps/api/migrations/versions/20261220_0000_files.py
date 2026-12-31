"""Uploaded files, page covers, image icons and profile pictures.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-20
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "files",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=True),
        sa.Column("page_id", sa.Uuid(), nullable=True),
        sa.Column("uploaded_by", sa.Uuid(), nullable=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("content_type", sa.Text(), nullable=True),
        sa.Column("upload_id", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "(completed_at IS NULL) = (content_type IS NULL)", name=op.f("ck_files_completed")
        ),
        sa.CheckConstraint("char_length(name) BETWEEN 1 AND 255", name=op.f("ck_files_name")),
        sa.CheckConstraint("size_bytes > 0", name=op.f("ck_files_size_bytes")),
        sa.ForeignKeyConstraint(
            ["page_id"], ["pages.id"], name="fk_files_page_id_pages", ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by"],
            ["users.id"],
            name="fk_files_uploaded_by_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name="fk_files_workspace_id_workspaces",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_files"),
    )
    op.create_index("ix_files_page_id", "files", ["page_id"], unique=False)
    op.create_index(
        "ix_files_unfinished",
        "files",
        ["created_at"],
        unique=False,
        postgresql_where=sa.text("completed_at IS NULL"),
    )
    op.create_index("ix_files_uploaded_by", "files", ["uploaded_by"], unique=False)
    op.create_index("ix_files_workspace", "files", ["workspace_id", "created_at"], unique=False)
    op.add_column("pages", sa.Column("icon_file_id", sa.Uuid(), nullable=True))
    op.add_column("pages", sa.Column("cover_preset", sa.Text(), nullable=True))
    op.add_column("pages", sa.Column("cover_file_id", sa.Uuid(), nullable=True))
    op.add_column(
        "pages", sa.Column("cover_position", sa.SmallInteger(), server_default="50", nullable=False)
    )
    op.add_column(
        "pages",
        sa.Column("full_width", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column(
        "pages",
        sa.Column("is_locked", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.create_index(
        "ix_pages_cover_file_id",
        "pages",
        ["cover_file_id"],
        unique=False,
        postgresql_where=sa.text("cover_file_id IS NOT NULL"),
    )
    op.create_index(
        "ix_pages_icon_file_id",
        "pages",
        ["icon_file_id"],
        unique=False,
        postgresql_where=sa.text("icon_file_id IS NOT NULL"),
    )
    op.create_foreign_key(
        "fk_pages_icon_file_id_files",
        "pages",
        "files",
        ["icon_file_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_pages_cover_file_id_files",
        "pages",
        "files",
        ["cover_file_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_check_constraint(
        op.f("ck_pages_icon"), "pages", "icon IS NULL OR icon_file_id IS NULL"
    )
    op.create_check_constraint(
        op.f("ck_pages_cover"), "pages", "cover_preset IS NULL OR cover_file_id IS NULL"
    )
    op.create_check_constraint(
        op.f("ck_pages_cover_position"), "pages", "cover_position BETWEEN 0 AND 100"
    )
    op.add_column("users", sa.Column("avatar_id", sa.Uuid(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "avatar_id")
    op.drop_constraint("fk_pages_cover_file_id_files", "pages", type_="foreignkey")
    op.drop_constraint("fk_pages_icon_file_id_files", "pages", type_="foreignkey")
    op.drop_index(
        "ix_pages_icon_file_id",
        table_name="pages",
        postgresql_where=sa.text("icon_file_id IS NOT NULL"),
    )
    op.drop_index(
        "ix_pages_cover_file_id",
        table_name="pages",
        postgresql_where=sa.text("cover_file_id IS NOT NULL"),
    )
    op.drop_column("pages", "is_locked")
    op.drop_column("pages", "full_width")
    op.drop_column("pages", "cover_position")
    op.drop_column("pages", "cover_file_id")
    op.drop_column("pages", "cover_preset")
    op.drop_column("pages", "icon_file_id")
    op.drop_index("ix_files_workspace", table_name="files")
    op.drop_index("ix_files_uploaded_by", table_name="files")
    op.drop_index(
        "ix_files_unfinished", table_name="files", postgresql_where=sa.text("completed_at IS NULL")
    )
    op.drop_index("ix_files_page_id", table_name="files")
    op.drop_table("files")
