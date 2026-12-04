"""Начальная схема Busyer 2026.0.1 для Personal и Enterprise."""

import sqlalchemy as sa
from alembic import op

revision = "2026_0_1"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("username", sa.String(40)),
        sa.Column("password_hash", sa.String(255)),
        sa.Column("role", sa.String(20), nullable=False, server_default="member"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="1"),
        sa.Column("failed_logins", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("locked_until", sa.DateTime(timezone=True)),
        sa.Column("timezone", sa.String(100), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("username", name="uq_users_username"),
        sa.CheckConstraint("role IN ('admin', 'member')", name="ck_users_role"),
    )
    op.create_table(
        "items",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("state", sa.String(20), nullable=False, server_default="inbox"),
        sa.Column("visibility", sa.String(20), nullable=False, server_default="private"),
        sa.Column("estimated_minutes", sa.Integer(), nullable=False, server_default="25"),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("due_date", sa.Date()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("id", "owner_id", name="uq_items_id_owner"),
        sa.CheckConstraint("kind IN ('resource', 'note', 'idea', 'task')", name="ck_items_kind"),
        sa.CheckConstraint("state IN ('inbox', 'done', 'archived')", name="ck_items_state"),
        sa.CheckConstraint("visibility IN ('private', 'shared')", name="ck_items_visibility"),
        sa.CheckConstraint("estimated_minutes BETWEEN 5 AND 480", name="ck_items_estimate"),
        sa.CheckConstraint("priority BETWEEN 0 AND 2", name="ck_items_priority"),
    )
    op.create_index("ix_items_owner_created", "items", ["owner_id", "created_at", "id"])
    op.create_index("ix_items_visibility_state", "items", ["visibility", "state"])
    op.create_table(
        "resource_details",
        sa.Column("item_id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("url", sa.String(2048), nullable=False),
        sa.Column("normalized_url", sa.String(2048), nullable=False),
        sa.Column("domain", sa.String(255), nullable=False),
        sa.ForeignKeyConstraint(
            ["item_id", "owner_id"], ["items.id", "items.owner_id"], ondelete="CASCADE"
        ),
        sa.UniqueConstraint("owner_id", "normalized_url", name="uq_resources_owner_url"),
    )
    op.create_table(
        "login_sessions",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("csrf_token", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_login_sessions_user_id", "login_sessions", ["user_id"])
    op.create_index("ix_login_sessions_expires_at", "login_sessions", ["expires_at"])
    op.create_table(
        "availability_windows",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("ends_at > starts_at", name="ck_windows_interval"),
    )
    op.create_index("ix_windows_owner_start", "availability_windows", ["owner_id", "starts_at"])
    op.create_table(
        "time_blocks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("window_id", sa.Uuid(), sa.ForeignKey("availability_windows.id"), nullable=False),
        sa.Column("item_id", sa.Uuid(), sa.ForeignKey("items.id"), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("state", sa.String(20), nullable=False, server_default="planned"),
        sa.CheckConstraint("ends_at > starts_at", name="ck_blocks_interval"),
        sa.CheckConstraint("state IN ('planned', 'done')", name="ck_blocks_state"),
    )
    op.create_index("ix_blocks_owner_start", "time_blocks", ["owner_id", "starts_at"])
    op.create_table(
        "audit_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("action", sa.String(60), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("audit_events")
    op.drop_index("ix_blocks_owner_start", table_name="time_blocks")
    op.drop_table("time_blocks")
    op.drop_index("ix_windows_owner_start", table_name="availability_windows")
    op.drop_table("availability_windows")
    op.drop_index("ix_login_sessions_expires_at", table_name="login_sessions")
    op.drop_index("ix_login_sessions_user_id", table_name="login_sessions")
    op.drop_table("login_sessions")
    op.drop_table("resource_details")
    op.drop_index("ix_items_visibility_state", table_name="items")
    op.drop_index("ix_items_owner_created", table_name="items")
    op.drop_table("items")
    op.drop_table("users")
