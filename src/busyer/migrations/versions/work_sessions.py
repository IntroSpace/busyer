"""Личные заметки и история занятий."""

import sqlalchemy as sa
from alembic import op

revision = "work_sessions"
down_revision = "linked_tasks"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "work_notes",
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("item_id", sa.Uuid(), sa.ForeignKey("items.id"), primary_key=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("next_step", sa.Text(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "focus_sessions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("item_id", sa.Uuid(), sa.ForeignKey("items.id"), nullable=False),
        sa.Column("booking_id", sa.Uuid(), sa.ForeignKey("time_blocks.id", ondelete="SET NULL")),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("next_step", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "finished_at IS NULL OR finished_at >= started_at", name="ck_focus_session_time"
        ),
    )
    op.create_index(
        "ix_focus_sessions_user_item", "focus_sessions", ["user_id", "item_id", "started_at"]
    )
    op.create_index(
        "uq_focus_sessions_active_user",
        "focus_sessions",
        ["user_id"],
        unique=True,
        sqlite_where=sa.text("finished_at IS NULL"),
        postgresql_where=sa.text("finished_at IS NULL"),
    )


def downgrade():
    op.drop_table("focus_sessions")
    op.drop_table("work_notes")
