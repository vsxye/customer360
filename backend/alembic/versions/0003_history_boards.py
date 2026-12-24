"""Persist dashboard permissions required by each saved conversation."""

import sqlalchemy as sa

from alembic import op

revision = "0003_history_boards"
down_revision = "0002_staff_workspaces"
branch_labels = None
depends_on = None


def upgrade():
    # Old bank histories retain their existing requires_bank flag.
    op.add_column(
        "staff_conversations",
        sa.Column("required_boards", sa.JSON, nullable=False, server_default="[]"),
    )


def downgrade():
    op.execute(
        "UPDATE staff_conversations SET requires_bank = true WHERE required_boards::text <> '[]'"
    )
    op.drop_column("staff_conversations", "required_boards")
