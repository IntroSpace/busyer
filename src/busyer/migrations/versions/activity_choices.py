"""Тип занятия для быстрого подбора."""

import sqlalchemy as sa
from alembic import op

revision = "activity_choices"
down_revision = "work_sessions"
branch_labels = None
depends_on = None


def upgrade():
    # ADD COLUMN с ограничением не пересоздаёт items и сохраняет внешние ключи SQLite.
    op.add_column(
        "items",
        sa.Column(
            "activity",
            sa.String(20),
            sa.CheckConstraint(
                "activity IN ('auto', 'read', 'build', 'organize')", name="ck_items_activity"
            ),
            nullable=False,
            server_default="auto",
        ),
    )


def downgrade():
    op.drop_column("items", "activity")
