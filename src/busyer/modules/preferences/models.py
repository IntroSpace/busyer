from uuid import UUID

from sqlalchemy import JSON, Boolean, CheckConstraint, ForeignKey, Integer, true
from sqlalchemy.orm import Mapped, mapped_column

from busyer.core.database import Base


class UserPreferences(Base):
    __tablename__ = "user_preferences"
    __table_args__ = (CheckConstraint("version > 0", name="ck_user_preferences_version"),)

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    values: Mapped[dict] = mapped_column(JSON, default=dict)
    version: Mapped[int] = mapped_column(Integer, default=1)


class WorkspaceFeatures(Base):
    __tablename__ = "workspace_features"
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_workspace_features_singleton"),
        CheckConstraint("version > 0", name="ck_workspace_features_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    previews: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    revisits: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    version: Mapped[int] = mapped_column(Integer, default=1)
