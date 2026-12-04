"""Проекты и индивидуальный прогресс в общих подборках. Старые записи сохраняются."""

import sqlalchemy as sa
from alembic import op

revision = "2026_1_0_projects"
down_revision = "2026_0_1"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "projects",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("visibility", sa.String(20), nullable=False),
        sa.Column("archived", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("id", "owner_id", name="uq_projects_id_owner"),
        sa.CheckConstraint("visibility IN ('private', 'shared')", name="ck_projects_visibility"),
    )
    op.create_index("ix_projects_owner_id", "projects", ["owner_id"])
    op.create_table(
        "project_entries",
        sa.Column("project_id", sa.Uuid(), primary_key=True),
        sa.Column("item_id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["project_id", "owner_id"], ["projects.id", "projects.owner_id"]),
        sa.ForeignKeyConstraint(["item_id", "owner_id"], ["items.id", "items.owner_id"]),
        sa.UniqueConstraint("item_id", name="uq_project_entries_item"),
    )
    op.create_table(
        "project_progress",
        sa.Column("project_id", sa.Uuid(), primary_key=True),
        sa.Column("item_id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id", "item_id"],
            ["project_entries.project_id", "project_entries.item_id"],
            ondelete="CASCADE",
        ),
    )

    op.create_index("ix_project_progress_user_item", "project_progress", ["user_id", "item_id"])


def downgrade():
    op.drop_table("project_progress")
    op.drop_table("project_entries")
    op.drop_table("projects")
