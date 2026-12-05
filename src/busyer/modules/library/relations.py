"""Связь задачи с материалом. Сама связь никогда не расширяет доступ к записям."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from busyer.core.errors import DomainError
from busyer.modules.accounts.models import User
from busyer.modules.library.models import Item, ItemSource
from busyer.modules.library.service import can_read, get_item


def attach_source(
    session: Session, user: User, task: Item, source_id: UUID, enterprise: bool
) -> None:
    source = get_item(session, user, source_id, enterprise, lock=True)
    if task.kind != "task" or source.kind == "task" or task.id == source.id:
        raise DomainError("Связать с материалом можно отдельную задачу.")
    existing = session.get(ItemSource, task.id)
    if existing and existing.source_id != source.id:
        raise DomainError("У задачи уже есть исходный материал.", 409)
    if not existing:
        session.add(ItemSource(task_id=task.id, source_id=source.id))
        session.flush()


def related_items(session: Session, user: User, item: Item, enterprise: bool):
    link = session.get(ItemSource, item.id)
    source = session.get(Item, link.source_id) if link else None
    if source and not can_read(user, source, enterprise):
        source = None
    # Права фильтруем в SQL до LIMIT: личные задачи коллег не занимают места в списке.
    from sqlalchemy import or_

    access = Item.owner_id == user.id
    if enterprise:
        access = or_(access, Item.visibility == "shared") if user.role != "admin" else True
    tasks = list(
        session.scalars(
            select(Item)
            .join(ItemSource, ItemSource.task_id == Item.id)
            .where(ItemSource.source_id == item.id, access, Item.state != "archived")
            .order_by(Item.created_at.desc(), Item.id)
            .limit(10)
        )
    )
    return source, tasks
