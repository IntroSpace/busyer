"""Короткий личный шаг и его снимок в расписании и истории."""

import sqlalchemy as sa
from alembic import op

revision = "next_step_duration"
down_revision = "task_checklists"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("work_notes", sa.Column("next_step_minutes", sa.Integer()))
    op.add_column(
        "time_blocks", sa.Column("step_title", sa.Text(), nullable=False, server_default="")
    )
    op.add_column("focus_sessions", sa.Column("goal", sa.Text(), nullable=False, server_default=""))


def downgrade():
    op.drop_column("focus_sessions", "goal")
    op.drop_column("time_blocks", "step_title")
    op.drop_column("work_notes", "next_step_minutes")
