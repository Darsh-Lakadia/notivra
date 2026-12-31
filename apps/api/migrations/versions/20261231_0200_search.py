"""Search: the words of every page in chunks, and typo-tolerant titles. Files: previews, and
the files each revision shows, so that files in use are never deleted.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-31
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | None = None
depends_on: str | None = None

TSV = (
    "setweight(to_tsvector('simple', f_unaccent(coalesce(title, ''))), 'A') || "
    "setweight(to_tsvector('simple', f_unaccent(body)), 'B')"
)


def upgrade() -> None:
    op.create_table(
        "search_chunks",
        sa.Column("page_id", sa.Uuid(), nullable=False),
        sa.Column("chunk_no", sa.Integer(), nullable=False),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column("body", sa.Text(), server_default="", nullable=False),
        sa.Column("tsv", postgresql.TSVECTOR(), sa.Computed(TSV, persisted=True), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["page_id"], ["pages.id"], name="fk_search_chunks_page_id_pages", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("page_id", "chunk_no", name="pk_search_chunks"),
    )
    op.create_index("ix_search_chunks_tsv", "search_chunks", ["tsv"], postgresql_using="gin")
    op.create_index(
        "ix_pages_title_trgm",
        "pages",
        [sa.text("f_unaccent(lower(title)) gin_trgm_ops")],
        postgresql_using="gin",
    )
    # Every page can be found by its title, and by the content it had when it was last saved.
    # Pages that change from now on are indexed again in chunks.
    op.execute(
        """
        INSERT INTO search_chunks (page_id, chunk_no, title, body)
        SELECT page.id, 0, page.title, coalesce(left((
            SELECT string_agg(part #>> '{}', ' ')
            FROM jsonb_path_query(document.snapshot, 'strict $.**.text') AS part
        ), 100000), '')
        FROM pages AS page
        LEFT JOIN documents AS document ON document.page_id = page.id
        """
    )

    op.add_column(
        "files", sa.Column("has_preview", sa.Boolean(), server_default="false", nullable=False)
    )
    op.add_column(
        "page_revisions",
        sa.Column("file_ids", postgresql.ARRAY(sa.Uuid()), server_default="{}", nullable=False),
    )
    op.create_index(
        "ix_page_revisions_file_ids", "page_revisions", ["file_ids"], postgresql_using="gin"
    )
    # Older revisions cannot be read here. They keep every file uploaded on their page, and every
    # file the page shows now.
    op.execute(
        """
        UPDATE page_revisions AS revision SET file_ids = coalesce(ARRAY(
            SELECT id FROM files WHERE files.page_id = revision.page_id
            UNION
            SELECT target_id FROM document_references AS reference
            WHERE reference.page_id = revision.page_id AND reference.target_type = 'file'
        ), '{}')
        """
    )


def downgrade() -> None:
    op.drop_index("ix_page_revisions_file_ids", table_name="page_revisions")
    op.drop_column("page_revisions", "file_ids")
    op.drop_column("files", "has_preview")
    op.drop_index("ix_pages_title_trgm", table_name="pages")
    op.drop_table("search_chunks")
