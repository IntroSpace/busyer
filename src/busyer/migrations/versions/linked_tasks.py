"""Задачи, созданные из материалов."""

import sqlalchemy as sa
from alembic import op

revision = "linked_tasks"
down_revision = "2026_1_1_archive_undo"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "item_sources",
        sa.Column(
            "task_id", sa.Uuid(), sa.ForeignKey("items.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column(
            "source_id", sa.Uuid(), sa.ForeignKey("items.id", ondelete="CASCADE"), nullable=False
        ),
        sa.CheckConstraint("task_id != source_id", name="ck_item_sources_distinct"),
    )
    op.create_index("ix_item_sources_source_id", "item_sources", ["source_id"])


def downgrade():
    op.drop_table("item_sources")
