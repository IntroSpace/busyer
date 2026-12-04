"""Журнал событий без паролей, текста заметок и содержимого ссылок."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, Session, mapped_column

from busyer.core.database import Base
from busyer.core.time import utc_now


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(60))
    target_id: Mapped[UUID] = mapped_column(Uuid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


def record_event(session: Session, actor_id: UUID, action: str, target_id: UUID) -> None:
    session.add(AuditEvent(actor_id=actor_id, action=action, target_id=target_id))
