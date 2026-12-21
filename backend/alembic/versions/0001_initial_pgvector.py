"""Initial pgvector catalog and audit tables.

Revision ID: 0001_initial_pgvector
Revises:
Create Date: 2026-12-21
"""

from __future__ import annotations

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector

from alembic import op

revision = "0001_initial_pgvector"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "query_catalog_embeddings",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("widget_id", sa.String(length=80), nullable=False),
        sa.Column("dashboard_id", sa.String(length=40), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("sql_template", sa.Text(), nullable=False),
        sa.Column("embedding", Vector(1024), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=True,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("widget_id"),
    )
    op.create_index(
        "ix_query_catalog_embeddings_dashboard_id",
        "query_catalog_embeddings",
        ["dashboard_id"],
    )

    op.create_table(
        "dashboard_audit_logs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("thread_id", sa.String(length=128), nullable=False),
        sa.Column("cif", sa.String(length=64), nullable=False),
        sa.Column("dashboard_id", sa.String(length=40), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("used_fallback", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("matched_widgets", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=True,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_dashboard_audit_logs_thread_id", "dashboard_audit_logs", ["thread_id"])
    op.create_index("ix_dashboard_audit_logs_cif", "dashboard_audit_logs", ["cif"])


def downgrade() -> None:
    op.drop_table("dashboard_audit_logs")
    op.drop_table("query_catalog_embeddings")
