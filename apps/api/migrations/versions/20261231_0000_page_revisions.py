"""Earlier versions of pages.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-31
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "page_revisions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("page_id", sa.Uuid(), nullable=False),
        sa.Column("state", sa.LargeBinary(), nullable=False),
        sa.Column("state_vector", sa.LargeBinary(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "char_length(name) BETWEEN 1 AND 100", name=op.f("ck_page_revisions_name")
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name="fk_page_revisions_created_by_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["page_id"],
            ["documents.page_id"],
            name="fk_page_revisions_page_id_documents",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_page_revisions"),
    )
    op.create_index("ix_page_revisions_created_by", "page_revisions", ["created_by"], unique=False)
    op.create_index(
        "ix_page_revisions_page", "page_revisions", ["page_id", "created_at"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_page_revisions_page", table_name="page_revisions")
    op.drop_index("ix_page_revisions_created_by", table_name="page_revisions")
    op.drop_table("page_revisions")
