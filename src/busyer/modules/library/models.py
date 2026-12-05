"""Общие поля записи и отдельные поля ссылки. У задач пока нет лишней таблицы."""

from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from busyer.core.database import Base
from busyer.core.time import utc_now


class Item(Base):
    __tablename__ = "items"
    __table_args__ = (
        UniqueConstraint("id", "owner_id", name="uq_items_id_owner"),
        CheckConstraint("kind IN ('resource', 'note', 'idea', 'task')", name="ck_items_kind"),
        CheckConstraint("state IN ('inbox', 'done', 'archived')", name="ck_items_state"),
        CheckConstraint("visibility IN ('private', 'shared')", name="ck_items_visibility"),
        CheckConstraint("estimated_minutes BETWEEN 5 AND 480", name="ck_items_estimate"),
        CheckConstraint(
            "activity IN ('auto', 'read', 'build', 'organize')", name="ck_items_activity"
        ),
        CheckConstraint("priority BETWEEN 0 AND 2", name="ck_items_priority"),
        Index("ix_items_owner_created", "owner_id", "created_at", "id"),
        Index("ix_items_visibility_state", "visibility", "state"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), default="resource")
    title: Mapped[str] = mapped_column(String(300))
    note: Mapped[str] = mapped_column(Text, default="")
    state: Mapped[str] = mapped_column(String(20), default="inbox", server_default="inbox")
    visibility: Mapped[str] = mapped_column(String(20), default="private", server_default="private")
    estimated_minutes: Mapped[int] = mapped_column(Integer, default=25, server_default="25")
    activity: Mapped[str] = mapped_column(String(20), default="auto", server_default="auto")
    priority: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    due_date: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, server_default=func.now()
    )
    resource: Mapped["Resource | None"] = relationship(
        back_populates="item", cascade="all, delete-orphan", uselist=False
    )

    project_entry: Mapped["ProjectEntry | None"] = relationship(  # noqa: F821
        back_populates="item", uselist=False, cascade="all, delete-orphan"
    )


class Resource(Base):
    __tablename__ = "resource_details"
    __table_args__ = (
        ForeignKeyConstraint(
            ["item_id", "owner_id"], ["items.id", "items.owner_id"], ondelete="CASCADE"
        ),
        UniqueConstraint("owner_id", "normalized_url", name="uq_resources_owner_url"),
    )

    item_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    owner_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    url: Mapped[str] = mapped_column(String(2048))
    normalized_url: Mapped[str] = mapped_column(String(2048))
    domain: Mapped[str] = mapped_column(String(255))
    page_title: Mapped[str | None] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    preview_image: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    preview_content_type: Mapped[str | None] = mapped_column(String(30))
    metadata_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    metadata_error: Mapped[str | None] = mapped_column(String(200))
    screenshot_image: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    screenshot_created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    screenshot_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    screenshot_error: Mapped[str | None] = mapped_column(String(200))
    item: Mapped[Item] = relationship(back_populates="resource")


class ItemSource(Base):
    """Задача ссылается на исходную запись, не копируя её содержимое."""

    __tablename__ = "item_sources"
    __table_args__ = (CheckConstraint("task_id != source_id", name="ck_item_sources_distinct"),)
    task_id: Mapped[UUID] = mapped_column(
        ForeignKey("items.id", ondelete="CASCADE"), primary_key=True
    )
    source_id: Mapped[UUID] = mapped_column(ForeignKey("items.id", ondelete="CASCADE"), index=True)


class ArchiveUndo(Base):
    """Короткоживущая отмена конкретного архивирования, без пользовательского текста."""

    __tablename__ = "archive_undo"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    item_id: Mapped[UUID] = mapped_column(ForeignKey("items.id", ondelete="CASCADE"))
    previous_state: Mapped[str] = mapped_column(String(20))
    archived_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    blocks: Mapped[list] = mapped_column(JSON)
