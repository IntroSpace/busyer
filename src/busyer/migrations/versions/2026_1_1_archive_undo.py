"""Отмена архивирования с восстановлением освобождённого расписания."""

import sqlalchemy as sa
from alembic import op

revision = "2026_1_1_archive_undo"
down_revision = "site_screenshots"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "archive_undo",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column(
            "actor_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "item_id", sa.Uuid(), sa.ForeignKey("items.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("previous_state", sa.String(20), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("blocks", sa.JSON(), nullable=False),
    )
    op.create_index("ix_archive_undo_expires_at", "archive_undo", ["expires_at"])


def downgrade():
    op.drop_table("archive_undo")
