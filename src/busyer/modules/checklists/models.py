"""Чек-лист принадлежит задаче и использует её правила доступа."""

from uuid import UUID

from sqlalchemy import JSON, CheckConstraint, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column

from busyer.core.database import Base


class TaskChecklist(Base):
    __tablename__ = "task_checklists"
    __table_args__ = (CheckConstraint("version > 0", name="ck_task_checklist_version"),)

    item_id: Mapped[UUID] = mapped_column(
        ForeignKey("items.id", ondelete="CASCADE"), primary_key=True
    )
    entries: Mapped[list] = mapped_column(JSON, default=list)
    version: Mapped[int] = mapped_column(Integer, default=1)
