"""Быстрый старт занимает реальное свободное время, сохраняя правила планировщика."""

from datetime import timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from busyer.core.errors import DomainError
from busyer.core.time import as_utc, utc_now
from busyer.modules.accounts.models import User
from busyer.modules.focus.choices import available_choices
from busyer.modules.focus.service import start_session
from busyer.modules.library.models import Item
from busyer.modules.planning.models import AvailabilityWindow
from busyer.modules.planning.schemas import WindowCreate
from busyer.modules.planning.service import (
    add_window,
    book_item,
    candidate_query,
    free_gaps,
    lock_busyer,
    window_blocks,
)


def start_now(
    session: Session,
    user: User,
    item_id: UUID,
    minutes: int,
    activity: str = "all",
    enterprise: bool = False,
    *,
    step_version: int | None = None,
):
    lock_busyer(session, user)
    step_title = ""
    if step_version is not None:
        choices = available_choices(session, user, enterprise, minutes, activity, item_id)
        choice = choices[0] if choices else None
        if choice is None or choice.step_version != step_version:
            raise DomainError("Маленький шаг изменился. Обнови подбор перед началом.", 409)
        item, duration, step_title = choice.item, choice.minutes, choice.step_title
    else:
        item = session.scalar(
            candidate_query(user, enterprise, minutes, activity).where(Item.id == item_id)
        )
        duration = item.estimated_minutes if item else 0
    if item is None:
        raise DomainError(
            "Запись больше не подходит: проверь доступ, длительность и план дня.", 409
        )
    now = utc_now()
    start = now.replace(second=0, microsecond=0)
    if now.second or now.microsecond:
        start += timedelta(minutes=1)
    end = start + timedelta(minutes=minutes)
    overlapping = list(
        session.scalars(
            select(AvailabilityWindow)
            .where(
                AvailabilityWindow.owner_id == user.id,
                AvailabilityWindow.starts_at < end,
                AvailabilityWindow.ends_at > start,
            )
            .order_by(AvailabilityWindow.starts_at)
        )
    )
    window = next((w for w in overlapping if as_utc(w.starts_at) <= start), None)
    if window:
        gaps = free_gaps(window, window_blocks(session, user, window), now=now)
        if not any(
            begin == start and min(finish, end) - begin >= timedelta(minutes=duration)
            for begin, finish in gaps
        ):
            raise DomainError(
                "Сейчас время в плане занято. Выбери другое окно или более короткое дело.", 409
            )
    else:
        # Если скоро начинается другое окно, используем только свободное время перед ним.
        if overlapping:
            end = min(end, as_utc(overlapping[0].starts_at))
        if end - start < timedelta(minutes=max(10, duration)):
            raise DomainError("До следующего окна недостаточно времени. Открой план дня.", 409)
        window = add_window(session, user, WindowCreate(starts_at=start, ends_at=end))
    block = book_item(
        session,
        user,
        window.id,
        item.id,
        enterprise,
        minutes=duration if step_title else None,
        step_title=step_title,
    )
    return start_session(session, user, item.id, enterprise, booking_id=block.id)
