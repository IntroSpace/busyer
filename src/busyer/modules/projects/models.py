"""Проекты объединяют записи; прогресс в общей подборке принадлежит участнику."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from busyer.core.database import Base
from busyer.core.time import utc_now


class Project(Base):
    __tablename__ = "projects"
    __table_args__ = (
        UniqueConstraint("id", "owner_id", name="uq_projects_id_owner"),
        CheckConstraint("visibility IN ('private', 'shared')", name="ck_projects_visibility"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    visibility: Mapped[str] = mapped_column(String(20), default="private")
    archived: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class ProjectEntry(Base):
    __tablename__ = "project_entries"
    __table_args__ = (
        ForeignKeyConstraint(["project_id", "owner_id"], ["projects.id", "projects.owner_id"]),
        ForeignKeyConstraint(["item_id", "owner_id"], ["items.id", "items.owner_id"]),
        UniqueConstraint("item_id", name="uq_project_entries_item"),
    )
    project_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    item_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    owner_id: Mapped[UUID] = mapped_column(Uuid)
    position: Mapped[int] = mapped_column(Integer, default=0)
    item: Mapped["Item"] = relationship(back_populates="project_entry")  # noqa: F821


class ProjectProgress(Base):
    __tablename__ = "project_progress"
    __table_args__ = (
        Index("ix_project_progress_user_item", "user_id", "item_id"),
        ForeignKeyConstraint(
            ["project_id", "item_id"],
            ["project_entries.project_id", "project_entries.item_id"],
            ondelete="CASCADE",
        ),
    )
    project_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    item_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
