"""Личные настройки интерфейса и функции установки."""

import sqlalchemy as sa
from alembic import op

revision = "interface_preferences"
down_revision = "activity_choices"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "user_preferences",
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("values", sa.JSON(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("version > 0", name="ck_user_preferences_version"),
    )
    table = op.create_table(
        "workspace_features",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("previews", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("revisits", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("id = 1", name="ck_workspace_features_singleton"),
        sa.CheckConstraint("version > 0", name="ck_workspace_features_version"),
    )
    op.bulk_insert(table, [{"id": 1, "previews": True, "revisits": True, "version": 1}])
    op.add_column(
        "item_attention",
        sa.Column("is_snoozed", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    # Старые явные отсрочки бережно оставляем на назначенных датах.
    op.execute("UPDATE item_attention SET is_snoozed = TRUE WHERE snooze_count > 0")


def downgrade():
    op.drop_column("item_attention", "is_snoozed")
    op.drop_table("workspace_features")
    op.drop_table("user_preferences")
