"""Add staff sign-in, session revocation, login throttling and private workspace history."""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0002_staff_workspaces"
down_revision = "0001_initial_pgvector"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "staff_accounts",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("username", sa.String(80), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("password_hash", sa.String(256), nullable=False),
        sa.Column("enabled", sa.Boolean, nullable=False),
        sa.Column("roles", sa.JSON, nullable=False),
        sa.Column("allowed_cifs", sa.JSON, nullable=False),
    )
    op.create_table(
        "staff_sessions",
        sa.Column("token_digest", sa.String(64), primary_key=True),
        sa.Column(
            "staff_id",
            sa.Integer,
            sa.ForeignKey("staff_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.BigInteger, nullable=False),
    )
    op.create_index("ix_staff_sessions_staff_id", "staff_sessions", ["staff_id"])
    op.create_index("ix_staff_sessions_expires_at", "staff_sessions", ["expires_at"])
    op.create_table(
        "staff_login_throttle",
        sa.Column("bucket", sa.String(96), primary_key=True),
        sa.Column("expires_at", sa.BigInteger, nullable=False),
        sa.Column("attempts", sa.Integer, nullable=False),
    )
    op.create_index("ix_staff_login_throttle_expires_at", "staff_login_throttle", ["expires_at"])
    op.create_table(
        "staff_conversations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "staff_id",
            sa.Integer,
            sa.ForeignKey("staff_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("demo", sa.Boolean, nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("dashboard_id", sa.String(40), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("cifs", sa.JSON, nullable=False),
        sa.Column("requires_bank", sa.Boolean, nullable=False),
        sa.Column("workspace", sa.JSON, nullable=False),
    )
    op.create_index(
        "ix_conversations_owner", "staff_conversations", ["staff_id", "demo", "updated_at"]
    )


def downgrade() -> None:
    op.drop_table("staff_conversations")
    op.drop_table("staff_login_throttle")
    op.drop_table("staff_sessions")
    op.drop_table("staff_accounts")
