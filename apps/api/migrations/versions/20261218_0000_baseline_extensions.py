"""Baseline: extensions and the immutable unaccent wrapper

Revision ID: 0001
Revises:
Create Date: 2026-12-18
"""

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | None = None
depends_on: str | None = None

EXTENSIONS = ("ltree", "pg_trgm", "btree_gin", "unaccent", "citext")


def upgrade() -> None:
    for extension in EXTENSIONS:
        op.execute(f"CREATE EXTENSION IF NOT EXISTS {extension} WITH SCHEMA public")
    # unaccent() is only STABLE because its dictionary is looked up through search_path. Naming
    # the dictionary explicitly makes it safe to mark IMMUTABLE, which generated columns and
    # indexes require.
    op.execute(
        """
        CREATE FUNCTION public.f_unaccent(text) RETURNS text
        LANGUAGE sql IMMUTABLE PARALLEL SAFE STRICT
        RETURN public.unaccent('public.unaccent'::regdictionary, $1)
        """
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION public.f_unaccent(text)")
    for extension in reversed(EXTENSIONS):
        op.execute(f"DROP EXTENSION IF EXISTS {extension}")
