"""Profile settings, password reset, email changes and workspaces

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-20
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "workspaces",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("icon", sa.Text(), nullable=True),
        sa.Column("is_personal", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("member_default_access", sa.Text(), server_default="can_edit", nullable=False),
        sa.Column(
            "members_can_invite", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "member_default_access IN ('can_view', 'can_comment', 'can_edit', 'full_access')",
            name=op.f("ck_workspaces_member_default_access"),
        ),
        sa.CheckConstraint("char_length(name) BETWEEN 1 AND 100", name=op.f("ck_workspaces_name")),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name="fk_workspaces_created_by_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_workspaces"),
    )
    op.create_index(
        "ix_workspaces_deleted_at",
        "workspaces",
        ["deleted_at"],
        unique=False,
        postgresql_where=sa.text("deleted_at IS NOT NULL"),
    )
    op.create_table(
        "workspace_invitations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("email", postgresql.CITEXT(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("invited_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "role IN ('admin', 'member', 'guest')", name=op.f("ck_workspace_invitations_role")
        ),
        sa.ForeignKeyConstraint(
            ["invited_by"],
            ["users.id"],
            name="fk_workspace_invitations_invited_by_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name="fk_workspace_invitations_workspace_id_workspaces",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_workspace_invitations"),
    )
    op.create_index(
        "ix_workspace_invitations_email", "workspace_invitations", ["email"], unique=False
    )
    op.create_index(
        "uq_workspace_invitations_open",
        "workspace_invitations",
        ["workspace_id", "email"],
        unique=True,
        postgresql_where=sa.text("closed_at IS NULL"),
    )
    op.create_table(
        "workspace_members",
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column(
            "joined_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("last_opened_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "role IN ('owner', 'admin', 'member', 'guest')", name=op.f("ck_workspace_members_role")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_workspace_members_user_id_users",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name="fk_workspace_members_workspace_id_workspaces",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("workspace_id", "user_id", name="pk_workspace_members"),
    )
    op.create_index("ix_workspace_members_user_id", "workspace_members", ["user_id"], unique=False)
    op.create_index(
        "uq_workspace_members_owner",
        "workspace_members",
        ["workspace_id"],
        unique=True,
        postgresql_where=sa.text("role = 'owner'"),
    )
    op.add_column("auth_tokens", sa.Column("new_email", postgresql.CITEXT(), nullable=True))
    # Migration 0002 gave these two a doubled prefix.
    op.drop_constraint(op.f("ck_auth_tokens_ck_auth_tokens_purpose"), "auth_tokens")
    op.execute(
        "ALTER TABLE users RENAME CONSTRAINT "
        "ck_users_ck_users_display_name TO ck_users_display_name"
    )
    op.create_check_constraint(
        op.f("ck_auth_tokens_purpose"),
        "auth_tokens",
        "purpose IN ('verify_email', 'reset_password', 'change_email')",
    )
    op.create_check_constraint(
        op.f("ck_auth_tokens_new_email"),
        "auth_tokens",
        "(purpose = 'change_email') = (new_email IS NOT NULL)",
    )
    op.add_column("users", sa.Column("locale", sa.Text(), nullable=True))
    op.add_column("users", sa.Column("timezone", sa.Text(), nullable=True))
    # Accounts from before this migration get the personal workspace that new ones start with.
    op.execute(
        """
        WITH created AS (
            INSERT INTO workspaces (id, name, is_personal, created_by)
            SELECT uuidv7(), left(display_name || '''s space', 100), true, id
            FROM users WHERE email_verified_at IS NOT NULL
            RETURNING id, created_by
        )
        INSERT INTO workspace_members (workspace_id, user_id, role)
        SELECT id, created_by, 'owner' FROM created
        """
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE users RENAME CONSTRAINT "
        "ck_users_display_name TO ck_users_ck_users_display_name"
    )
    op.drop_column("users", "timezone")
    op.drop_column("users", "locale")
    op.execute("DELETE FROM auth_tokens WHERE purpose <> 'verify_email'")
    op.drop_constraint(op.f("ck_auth_tokens_new_email"), "auth_tokens")
    op.drop_constraint(op.f("ck_auth_tokens_purpose"), "auth_tokens")
    op.create_check_constraint(
        op.f("ck_auth_tokens_ck_auth_tokens_purpose"), "auth_tokens", "purpose IN ('verify_email')"
    )
    op.drop_column("auth_tokens", "new_email")
    op.drop_index(
        "uq_workspace_members_owner",
        table_name="workspace_members",
        postgresql_where=sa.text("role = 'owner'"),
    )
    op.drop_index("ix_workspace_members_user_id", table_name="workspace_members")
    op.drop_table("workspace_members")
    op.drop_index(
        "uq_workspace_invitations_open",
        table_name="workspace_invitations",
        postgresql_where=sa.text("closed_at IS NULL"),
    )
    op.drop_index("ix_workspace_invitations_email", table_name="workspace_invitations")
    op.drop_table("workspace_invitations")
    op.drop_index(
        "ix_workspaces_deleted_at",
        table_name="workspaces",
        postgresql_where=sa.text("deleted_at IS NOT NULL"),
    )
    op.drop_table("workspaces")
