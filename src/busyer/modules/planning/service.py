"""Планирование в явных свободных окнах. Все изменения — в транзакции вызывающего кода."""

from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import case, or_, select, update
from sqlalchemy.orm import Session, joinedload

from busyer.core.audit import record_event
from busyer.core.errors import DomainError
from busyer.core.time import as_utc, utc_now
from busyer.modules.accounts.models import User
from busyer.modules.library.models import Item
from busyer.modules.library.service import can_read
from busyer.modules.planning.models import AvailabilityWindow, TimeBlock
from busyer.modules.planning.schemas import WindowCreate
from busyer.modules.projects.models import ProjectProgress


def lock_busyer(session: Session, user: User) -> None:
    # Одна строка пользователя сериализует изменение его расписания в PostgreSQL.
    if session.get_bind().dialect.name == "sqlite":
        # В SQLite FOR UPDATE нет. Начинаем запись до чтения свободных промежутков.
        session.execute(update(User).where(User.id == user.id).values(id=User.id))
    else:
        session.scalar(select(User.id).where(User.id == user.id).with_for_update())


def add_window(session: Session, user: User, data: WindowCreate) -> AvailabilityWindow:
    lock_busyer(session, user)
    start, end = as_utc(data.starts_at), as_utc(data.ends_at)
    duration = (end - start).total_seconds() / 60
    if not 10 <= duration <= 720:
        raise DomainError("Свободное окно должно длиться от 10 минут до 12 часов.")
    if end <= utc_now():
        raise DomainError("Добавь окно, в котором ещё осталось время.")
    if session.scalar(
        select(AvailabilityWindow.id).where(
            AvailabilityWindow.owner_id == user.id,
            AvailabilityWindow.starts_at < end,
            AvailabilityWindow.ends_at > start,
        )
    ):
        raise DomainError("Это окно пересекается с уже добавленным.", 409)
    window = AvailabilityWindow(owner_id=user.id, starts_at=start, ends_at=end)
    session.add(window)
    session.flush()
    record_event(session, user.id, "window.created", window.id)
    return window


def get_window(session: Session, user: User, window_id: UUID) -> AvailabilityWindow:
    window = session.get(AvailabilityWindow, window_id)
    if window is None or window.owner_id != user.id:
        raise DomainError("Свободное окно не найдено.", 404)
    return window


def window_blocks(session: Session, user: User, window: AvailabilityWindow) -> list[TimeBlock]:
    return list(
        session.scalars(
            select(TimeBlock)
            .options(joinedload(TimeBlock.item))
            .where(TimeBlock.owner_id == user.id, TimeBlock.window_id == window.id)
            .order_by(TimeBlock.starts_at)
        )
    )


def free_gaps(
    window: AvailabilityWindow, blocks: list[TimeBlock], now: datetime | None = None
) -> list[tuple[datetime, datetime]]:
    now = as_utc(now or utc_now())
    # Не ставим начало занятия в уже прошедшие секунды текущей минуты.
    if now.second or now.microsecond:
        now = now.replace(second=0, microsecond=0) + timedelta(minutes=1)
    cursor = max(as_utc(window.starts_at), now)
    end = as_utc(window.ends_at)
    gaps = []
    for block in sorted(blocks, key=lambda entry: as_utc(entry.starts_at)):
        start, finish = as_utc(block.starts_at), as_utc(block.ends_at)
        if start > cursor and cursor < end:
            gaps.append((cursor, min(start, end)))
        cursor = max(cursor, finish)
    if cursor < end:
        gaps.append((cursor, end))
    return gaps


def candidate_query(
    user: User, enterprise: bool = False, max_minutes: int = 480, activity: str = "all"
):
    visibility = Item.owner_id == user.id
    if enterprise:
        visibility = or_(visibility, Item.visibility == "shared")
    booked = select(TimeBlock.item_id).where(
        TimeBlock.owner_id == user.id, TimeBlock.state == "planned"
    )
    statement = select(Item).where(
        visibility,
        Item.state == "inbox",
        Item.id.not_in(booked),
        Item.id.not_in(select(ProjectProgress.item_id).where(ProjectProgress.user_id == user.id)),
        Item.estimated_minutes <= max_minutes,
    )
    if activity != "all":
        inferred = case(
            (Item.kind == "resource", "read"), (Item.kind == "task", "build"), else_="organize"
        )
        statement = statement.where(
            case((Item.activity == "auto", inferred), else_=Item.activity) == activity
        )
    return statement.order_by(
        Item.priority.desc(), Item.due_date.asc().nulls_last(), Item.created_at, Item.id
    )


def candidates(
    session: Session, user: User, enterprise: bool = False, max_minutes: int = 480, limit: int = 30
) -> list[Item]:
    return list(session.scalars(candidate_query(user, enterprise, max_minutes).limit(limit)))


def book_item(
    session: Session,
    user: User,
    window_id: UUID,
    item_id: UUID,
    enterprise: bool = False,
    *,
    minutes: int | None = None,
    step_title: str = "",
) -> TimeBlock:
    lock_busyer(session, user)
    window = get_window(session, user, window_id)
    item = session.scalar(
        select(Item)
        .where(Item.id == item_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if item is None or not can_read(user, item, enterprise):
        raise DomainError("Запись не найдена.", 404)
    if session.scalar(
        select(ProjectProgress.item_id).where(
            ProjectProgress.user_id == user.id, ProjectProgress.item_id == item.id
        )
    ):
        raise DomainError("Материал уже пройден. Сначала верни его в работу в подборке.")
    if item.state != "inbox":
        raise DomainError("Верни запись во входящие перед планированием.")
    if session.scalar(
        select(TimeBlock.id).where(
            TimeBlock.owner_id == user.id,
            TimeBlock.item_id == item.id,
            TimeBlock.state == "planned",
        )
    ):
        raise DomainError("У этой записи уже есть запланированное время.", 409)
    if minutes is not None and (not step_title or not 5 <= minutes < item.estimated_minutes):
        raise DomainError("Проверь длительность маленького шага.")
    length = timedelta(minutes=minutes if minutes is not None else item.estimated_minutes)
    for start, end in free_gaps(window, window_blocks(session, user, window)):
        if end - start >= length:
            block = TimeBlock(
                owner_id=user.id,
                item_id=item.id,
                window_id=window.id,
                starts_at=start,
                ends_at=start + length,
                step_title=step_title,
            )
            session.add(block)
            session.flush()
            record_event(session, user.id, "block.created", block.id)
            return block
    raise DomainError("Для этой записи в окне не осталось достаточно времени.", 409)


def fill_window(session: Session, user: User, window_id: UUID, enterprise: bool = False) -> int:
    lock_busyer(session, user)
    window = get_window(session, user, window_id)
    count = 0
    while True:
        gaps = free_gaps(window, window_blocks(session, user, window))
        max_minutes = max(
            (int((end - start).total_seconds() // 60) for start, end in gaps), default=0
        )
        suitable = candidates(session, user, enterprise, max_minutes=max_minutes, limit=1)
        if not suitable:
            break
        book_item(session, user, window.id, suitable[0].id, enterprise)
        count += 1
    if not count:
        raise DomainError("Нет подходящих записей: проверь длительность и свободное время.")
    return count


def remove_window(session: Session, user: User, window_id: UUID) -> None:
    lock_busyer(session, user)
    window = get_window(session, user, window_id)
    if window_blocks(session, user, window):
        raise DomainError(
            "Сначала убери занятия из окна. Завершённые занятия остаются в истории.", 409
        )
    session.delete(window)
    record_event(session, user.id, "window.removed", window.id)


def change_block(session: Session, user: User, block_id: UUID, action: str) -> None:
    lock_busyer(session, user)
    block = session.get(TimeBlock, block_id)
    if block is None or block.owner_id != user.id:
        raise DomainError("Занятие не найдено.", 404)
    if action == "complete":
        if as_utc(block.starts_at) > utc_now():
            raise DomainError("Это занятие ещё не началось.")
        block.state = "done"
    elif action == "cancel":
        if block.state == "done":
            raise DomainError("Завершённое занятие сохранено в истории.")
        session.delete(block)
    else:
        raise DomainError("Неизвестное действие.")
    record_event(session, user.id, f"block.{action}", block.id)
