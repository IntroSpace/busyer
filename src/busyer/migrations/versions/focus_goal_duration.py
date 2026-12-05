"""Снимок длительности короткого шага в истории занятий."""

import sqlalchemy as sa
from alembic import op

revision = "focus_goal_duration"
down_revision = "reading_marker"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("focus_sessions", sa.Column("goal_minutes", sa.Integer()))
    # Сохраняем длительность шагов, уже начатых на промежуточной схеме.
    duration = (
        "EXTRACT(EPOCH FROM (ends_at - starts_at)) / 60"
        if op.get_bind().dialect.name == "postgresql"
        else "(julianday(ends_at) - julianday(starts_at)) * 1440"
    )
    op.execute(f"""UPDATE focus_sessions SET goal_minutes = (
        SELECT CAST(ROUND({duration}) AS INTEGER)
        FROM time_blocks WHERE time_blocks.id = focus_sessions.booking_id
    ) WHERE goal != '' AND booking_id IS NOT NULL""")


def downgrade():
    op.drop_column("focus_sessions", "goal_minutes")
