"""Снимки сайтов хранятся отдельно от прежних Open Graph обложек."""

import sqlalchemy as sa
from alembic import op

revision = "site_screenshots"
down_revision = "2026_1_0_previews"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("resource_details", sa.Column("screenshot_image", sa.LargeBinary()))
    op.add_column(
        "resource_details", sa.Column("screenshot_created_at", sa.DateTime(timezone=True))
    )
    op.add_column(
        "resource_details", sa.Column("screenshot_checked_at", sa.DateTime(timezone=True))
    )
    op.add_column("resource_details", sa.Column("screenshot_error", sa.String(200)))


def downgrade():
    op.drop_column("resource_details", "screenshot_error")
    op.drop_column("resource_details", "screenshot_checked_at")
    op.drop_column("resource_details", "screenshot_created_at")
    op.drop_column("resource_details", "screenshot_image")
