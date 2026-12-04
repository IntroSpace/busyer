"""Индивидуальные даты возвращения к записям."""

import sqlalchemy as sa
from alembic import op

revision = "2026_1_0_revisits"
down_revision = "2026_1_0_projects"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "item_attention",
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("item_id", sa.Uuid(), sa.ForeignKey("items.id"), primary_key=True),
        sa.Column("next_review_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_opened_at", sa.DateTime(timezone=True)),
        sa.Column("snooze_count", sa.Integer(), nullable=False),
    )
    op.create_index("ix_item_attention_next_review_at", "item_attention", ["next_review_at"])


def downgrade():
    op.drop_table("item_attention")
