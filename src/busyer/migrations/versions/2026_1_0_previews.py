"""Кеш публичных метаданных и обложек ссылок."""

import sqlalchemy as sa
from alembic import op

revision = "2026_1_0_previews"
down_revision = "2026_1_0_revisits"
branch_labels = None
depends_on = None


def upgrade():
    for column in (
        sa.Column("page_title", sa.String(300)),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("preview_image", sa.LargeBinary()),
        sa.Column("preview_content_type", sa.String(30)),
        sa.Column("metadata_checked_at", sa.DateTime(timezone=True)),
        sa.Column("metadata_error", sa.String(200)),
    ):
        op.add_column("resource_details", column)


def downgrade():
    for name in (
        "metadata_error",
        "metadata_checked_at",
        "preview_content_type",
        "preview_image",
        "description",
        "page_title",
    ):
        op.drop_column("resource_details", name)
