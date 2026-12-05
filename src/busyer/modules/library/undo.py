"""Отменяем только своё недавнее архивирование и только целиком, без потери расписания."""

import secrets
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from busyer.core.audit import record_event
from busyer.core.errors import DomainError
from busyer.core.time import as_utc, utc_now
from busyer.modules.accounts.models import User
from busyer.modules.accounts.service import token_hash
from busyer.modules.library.models import ArchiveUndo, Item
from busyer.modules.library.service import can_read, change_state, get_item
from busyer.modules.planning.models import AvailabilityWindow, TimeBlock
from busyer.modules.planning.service import lock_busyer
from busyer.modules.projects.models import ProjectProgress


def archive_with_undo(session: Session, user: User, item: Item, enterprise: bool) -> str | None:
    if item.state == "archived":
        return None
    blocks = list(
        session.scalars(
            select(TimeBlock)
            .where(TimeBlock.item_id == item.id, TimeBlock.state == "planned")
            .with_for_update()
        )
    )
    snapshot = [
        {
            "id": str(block.id),
            "owner_id": str(block.owner_id),
            "window_id": str(block.window_id),
            "starts_at": as_utc(block.starts_at).isoformat(),
            "ends_at": as_utc(block.ends_at).isoformat(),
            "step_title": block.step_title,
        }
        for block in blocks
    ]
    previous_state = item.state
    change_state(session, user, item, "archived", enterprise)
    session.flush()
    now = utc_now()
    expired = select(ArchiveUndo.token_hash).where(ArchiveUndo.expires_at <= now).limit(100)
    # Не ждём отмену, которая уже держит свой токен и блокирует расписание.
    session.execute(
        delete(ArchiveUndo).where(
            ArchiveUndo.token_hash.in_(expired.with_for_update(skip_locked=True))
        )
    )
    token = secrets.token_urlsafe(32)
    session.add(
        ArchiveUndo(
            token_hash=token_hash(token),
            actor_id=user.id,
            item_id=item.id,
            previous_state=previous_state,
            archived_at=item.updated_at,
            expires_at=now + timedelta(seconds=60),
            blocks=snapshot,
        )
    )
    return token


def undo_archive(session: Session, user: User, token: str, enterprise: bool) -> Item:
    undo = session.scalar(
        select(ArchiveUndo).where(ArchiveUndo.token_hash == token_hash(token)).with_for_update()
    )
    if undo is None or undo.actor_id != user.id or as_utc(undo.expires_at) <= utc_now():
        raise DomainError("Время отмены истекло. Запись можно вернуть из архива.", 409)
    # Как и book_item, сначала блокируем расписания, затем запись. Порядок UUID
    # одинаков для всех запросов, в том числе для общих записей компании.
    owners = {}
    for owner_id in sorted({UUID(block["owner_id"]) for block in undo.blocks}):
        owner = session.get(User, owner_id)
        if owner is None:
            raise DomainError("Расписание изменилось. Верни запись из архива вручную.", 409)
        lock_busyer(session, owner)
        owners[owner_id] = owner
    item = get_item(session, user, undo.item_id, enterprise, edit=True)
    if item.state != "archived" or as_utc(item.updated_at) != as_utc(undo.archived_at):
        raise DomainError("После архивирования запись изменилась. Обнови страницу.", 409)
    restored = []
    for saved in undo.blocks:
        owner_id = UUID(saved["owner_id"])
        window = session.get(AvailabilityWindow, UUID(saved["window_id"]))
        start, end = (
            datetime.fromisoformat(saved["starts_at"]),
            datetime.fromisoformat(saved["ends_at"]),
        )
        conflict = session.scalar(
            select(TimeBlock.id).where(
                TimeBlock.owner_id == owner_id, TimeBlock.starts_at < end, TimeBlock.ends_at > start
            )
        )
        already_planned = session.scalar(
            select(TimeBlock.id).where(
                TimeBlock.owner_id == owner_id,
                TimeBlock.item_id == item.id,
                TimeBlock.state == "planned",
            )
        )
        completed = session.scalar(
            select(ProjectProgress.item_id).where(
                ProjectProgress.user_id == owner_id, ProjectProgress.item_id == item.id
            )
        )
        if (
            window is None
            or window.owner_id != owner_id
            or not can_read(owners[owner_id], item, enterprise)
            or start < as_utc(window.starts_at)
            or end > as_utc(window.ends_at)
            or end <= utc_now()
            or conflict
            or already_planned
            or completed
        ):
            raise DomainError(
                "Освобождённое время уже изменилось. Верни запись из архива и запланируй заново.",
                409,
            )
        restored.append(
            TimeBlock(
                id=UUID(saved["id"]),
                owner_id=owner_id,
                item_id=item.id,
                window_id=window.id,
                starts_at=start,
                ends_at=end,
                state="planned",
                step_title=saved.get("step_title", ""),
            )
        )
    item.state = undo.previous_state
    session.add_all(restored)
    session.delete(undo)
    record_event(session, user.id, "item.archive_undone", item.id)
    return item
