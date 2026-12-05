from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from busyer.core.database import Base
from busyer.core.time import utc_now


class WorkNote(Base):
    """Текущая личная заметка участника к записи, независимо от общего текста."""

    __tablename__ = "work_notes"
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    item_id: Mapped[UUID] = mapped_column(ForeignKey("items.id"), primary_key=True)
    body: Mapped[str] = mapped_column(Text, default="")
    next_step: Mapped[str] = mapped_column(Text, default="")
    position: Mapped[str] = mapped_column(String(200), default="", server_default="")
    next_step_minutes: Mapped[int | None] = mapped_column(Integer)
    version: Mapped[int] = mapped_column(Integer, default=1)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class FocusSession(Base):
    """История подходов. Завершение подхода не завершает саму запись."""

    __tablename__ = "focus_sessions"
    __table_args__ = (
        Index("ix_focus_sessions_user_item", "user_id", "item_id", "started_at"),
        Index(
            "uq_focus_sessions_active_user",
            "user_id",
            unique=True,
            sqlite_where=text("finished_at IS NULL"),
            postgresql_where=text("finished_at IS NULL"),
        ),
        CheckConstraint(
            "finished_at IS NULL OR finished_at >= started_at", name="ck_focus_session_time"
        ),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    item_id: Mapped[UUID] = mapped_column(ForeignKey("items.id"))
    goal_minutes: Mapped[int | None] = mapped_column(Integer)
    goal: Mapped[str] = mapped_column(Text, default="", server_default="")
    booking_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("time_blocks.id", ondelete="SET NULL")
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    body: Mapped[str] = mapped_column(Text, default="")
    next_step: Mapped[str] = mapped_column(Text, default="")
