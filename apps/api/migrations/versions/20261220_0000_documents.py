"""The content of pages.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-20
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "documents",
        sa.Column("page_id", sa.Uuid(), nullable=False),
        sa.Column("state", sa.LargeBinary(), nullable=False),
        sa.Column("snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("snapshot_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["page_id"], ["pages.id"], name="fk_documents_page_id_pages", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("page_id", name="pk_documents"),
    )
    op.create_table(
        "document_references",
        sa.Column("page_id", sa.Uuid(), nullable=False),
        sa.Column("target_type", sa.Text(), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "target_type IN ('page', 'user', 'file')",
            name=op.f("ck_document_references_target_type"),
        ),
        sa.ForeignKeyConstraint(
            ["page_id"],
            ["documents.page_id"],
            name="fk_document_references_page_id_documents",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "page_id", "target_type", "target_id", name="pk_document_references"
        ),
    )
    op.create_index(
        "ix_document_references_target",
        "document_references",
        ["target_type", "target_id"],
        unique=False,
    )
    op.create_table(
        "document_updates",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("page_id", sa.Uuid(), nullable=False),
        sa.Column("data", sa.LargeBinary(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["page_id"],
            ["documents.page_id"],
            name="fk_document_updates_page_id_documents",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_document_updates"),
    )
    op.create_index(
        "ix_document_updates_page_id", "document_updates", ["page_id", "id"], unique=False
    )
    # Rows come and go quickly, so clean up early.
    op.execute("ALTER TABLE document_updates SET (autovacuum_vacuum_scale_factor = 0.02)")
    op.add_column("pages", sa.Column("updated_by", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_pages_updated_by_users",
        "pages",
        "users",
        ["updated_by"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_pages_updated_by_users", "pages", type_="foreignkey")
    op.drop_column("pages", "updated_by")
    op.drop_index("ix_document_updates_page_id", table_name="document_updates")
    op.drop_table("document_updates")
    op.drop_index("ix_document_references_target", table_name="document_references")
    op.drop_table("document_references")
    op.drop_table("documents")
