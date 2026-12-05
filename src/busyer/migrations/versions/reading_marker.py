"""Личная текстовая отметка места в материале."""

import sqlalchemy as sa
from alembic import op

revision = "reading_marker"
down_revision = "next_step_duration"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "work_notes", sa.Column("position", sa.String(200), nullable=False, server_default="")
    )


def downgrade():
    op.drop_column("work_notes", "position")
