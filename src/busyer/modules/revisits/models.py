from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, false
from sqlalchemy.orm import Mapped, mapped_column

from busyer.core.database import Base


class ItemAttention(Base):
    __tablename__ = "item_attention"
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    item_id: Mapped[UUID] = mapped_column(ForeignKey("items.id"), primary_key=True)
    next_review_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    last_opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    snooze_count: Mapped[int] = mapped_column(Integer, default=0)
    is_snoozed: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
