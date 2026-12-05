"""Общие шаги задачи, отдельная версия документа для защиты от конфликтов."""

import sqlalchemy as sa
from alembic import op

revision = "task_checklists"
down_revision = "interface_preferences"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "task_checklists",
        sa.Column(
            "item_id", sa.Uuid(), sa.ForeignKey("items.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("entries", sa.JSON(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("version > 0", name="ck_task_checklist_version"),
    )


def downgrade():
    op.drop_table("task_checklists")
