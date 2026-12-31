"""Databases: page kinds, properties, options, values and views.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-31
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | None = None
depends_on: str | None = None


def _when(condition: str) -> sa.TextClause:
    return sa.text(condition)


def upgrade() -> None:
    op.add_column("pages", sa.Column("kind", sa.Text(), server_default="page", nullable=False))
    op.create_check_constraint(
        op.f("ck_pages_kind"), "pages", "kind IN ('page', 'database', 'row')"
    )
    op.create_check_constraint(
        op.f("ck_pages_row_parent"), "pages", "kind <> 'row' OR parent_id IS NOT NULL"
    )

    op.create_table(
        "database_properties",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("database_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column(
            "config",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
        sa.Column("position", sa.Text(collation="C"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "char_length(name) BETWEEN 1 AND 200", name=op.f("ck_database_properties_name")
        ),
        sa.CheckConstraint(
            "type IN ('title', 'text', 'number', 'select', 'multi_select', 'date', 'checkbox', "
            "'url', 'email', 'person', 'relation', 'rollup', 'formula')",
            name=op.f("ck_database_properties_type"),
        ),
        sa.ForeignKeyConstraint(
            ["database_id"],
            ["pages.id"],
            name="fk_database_properties_database_id_pages",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_database_properties"),
        sa.UniqueConstraint("database_id", "name", name="uq_database_properties_database_id_name"),
    )
    op.create_index(
        "ix_database_properties_database", "database_properties", ["database_id", "position"]
    )
    op.create_index(
        "uq_database_properties_title",
        "database_properties",
        ["database_id"],
        unique=True,
        postgresql_where=_when("type = 'title'"),
    )

    op.create_table(
        "property_options",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("property_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("color", sa.Text(), server_default="default", nullable=False),
        sa.Column("position", sa.Text(collation="C"), nullable=False),
        sa.CheckConstraint(
            "char_length(name) BETWEEN 1 AND 100", name=op.f("ck_property_options_name")
        ),
        sa.ForeignKeyConstraint(
            ["property_id"],
            ["database_properties.id"],
            name="fk_property_options_property_id_database_properties",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_property_options"),
        sa.UniqueConstraint("property_id", "name", name="uq_property_options_property_id_name"),
    )

    op.create_table(
        "row_values",
        sa.Column("row_id", sa.Uuid(), nullable=False),
        sa.Column("property_id", sa.Uuid(), nullable=False),
        sa.Column("database_id", sa.Uuid(), nullable=False),
        sa.Column("value_text", sa.Text(), nullable=True),
        sa.Column("value_number", sa.Double(), nullable=True),
        sa.Column("value_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("value_date_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("value_date_has_time", sa.Boolean(), nullable=True),
        sa.Column("value_bool", sa.Boolean(), nullable=True),
        sa.Column("value_option_id", sa.Uuid(), nullable=True),
        sa.Column("compute_error", sa.Text(), nullable=True),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["database_id"],
            ["pages.id"],
            name="fk_row_values_database_id_pages",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["property_id"],
            ["database_properties.id"],
            name="fk_row_values_property_id_database_properties",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["row_id"], ["pages.id"], name="fk_row_values_row_id_pages", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"], ["users.id"], name="fk_row_values_updated_by_users", ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["value_option_id"],
            ["property_options.id"],
            name="fk_row_values_value_option_id_property_options",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("row_id", "property_id", name="pk_row_values"),
    )
    op.create_index("ix_row_values_database", "row_values", ["database_id"])
    for name, value_column in (
        ("number", "value_number"),
        ("date", "value_date"),
        ("option", "value_option_id"),
        ("bool", "value_bool"),
    ):
        op.create_index(
            f"ix_row_values_{name}",
            "row_values",
            ["property_id", value_column, "row_id"],
            postgresql_where=_when(f"{value_column} IS NOT NULL"),
        )
    op.create_index(
        "ix_row_values_text",
        "row_values",
        ["property_id", sa.text("lower(value_text) text_pattern_ops"), "row_id"],
        postgresql_where=_when("value_text IS NOT NULL"),
    )

    op.create_table(
        "row_value_items",
        sa.Column("row_id", sa.Uuid(), nullable=False),
        sa.Column("property_id", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("database_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), server_default="0", nullable=False),
        sa.ForeignKeyConstraint(
            ["database_id"],
            ["pages.id"],
            name="fk_row_value_items_database_id_pages",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["property_id"],
            ["database_properties.id"],
            name="fk_row_value_items_property_id_database_properties",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["row_id"], ["pages.id"], name="fk_row_value_items_row_id_pages", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("row_id", "property_id", "item_id", name="pk_row_value_items"),
    )
    op.create_index("ix_row_value_items_property", "row_value_items", ["property_id", "item_id"])
    op.create_index("ix_row_value_items_item", "row_value_items", ["item_id"])
    op.create_index("ix_row_value_items_database", "row_value_items", ["database_id"])

    op.create_table(
        "database_views",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("database_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column(
            "config",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
        sa.Column("position", sa.Text(collation="C"), nullable=False),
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
        sa.CheckConstraint(
            "char_length(name) BETWEEN 1 AND 100", name=op.f("ck_database_views_name")
        ),
        sa.CheckConstraint(
            "type IN ('table', 'board', 'list', 'gallery', 'calendar')",
            name=op.f("ck_database_views_type"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name="fk_database_views_created_by_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["database_id"],
            ["pages.id"],
            name="fk_database_views_database_id_pages",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_database_views"),
    )
    op.create_index("ix_database_views_database", "database_views", ["database_id", "position"])


def downgrade() -> None:
    op.drop_table("database_views")
    op.drop_table("row_value_items")
    op.drop_table("row_values")
    op.drop_table("property_options")
    op.drop_table("database_properties")
    op.drop_constraint(op.f("ck_pages_row_parent"), "pages", type_="check")
    op.drop_constraint(op.f("ck_pages_kind"), "pages", type_="check")
    op.drop_column("pages", "kind")
