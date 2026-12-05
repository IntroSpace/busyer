"""Личные заметки и занятия. Транзакцией управляет вызывающий код."""

from datetime import timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from busyer.core.audit import record_event
from busyer.core.errors import DomainError
from busyer.core.time import as_utc, utc_now
from busyer.modules.accounts.models import User
from busyer.modules.focus.models import FocusSession, WorkNote
from busyer.modules.focus.schemas import WorkNoteWrite
from busyer.modules.library.service import get_item
from busyer.modules.planning.models import TimeBlock
from busyer.modules.planning.service import change_block, lock_busyer
from busyer.modules.projects.models import ProjectProgress


def current_session(session: Session, user: User) -> FocusSession | None:
    return session.scalar(
        select(FocusSession).where(
            FocusSession.user_id == user.id, FocusSession.finished_at.is_(None)
        )
    )


def work_note(session: Session, user: User, item_id: UUID) -> WorkNote | None:
    return session.get(WorkNote, (user.id, item_id))


def history(session: Session, user: User, item_id: UUID) -> list[FocusSession]:
    return list(
        session.scalars(
            select(FocusSession)
            .where(
                FocusSession.user_id == user.id,
                FocusSession.item_id == item_id,
                FocusSession.finished_at.is_not(None),
            )
            .order_by(FocusSession.started_at.desc(), FocusSession.id)
            .limit(10)
        )
    )


def save_note(
    session: Session, user: User, item_id: UUID, data: WorkNoteWrite, enterprise: bool = False
) -> WorkNote:
    lock_busyer(session, user)
    item = get_item(session, user, item_id, enterprise, lock=True)
    if data.next_step_minutes is not None and item.kind != "task":
        raise DomainError("Маленький шаг с длительностью доступен только у задачи.")
    note = work_note(session, user, item_id)
    version = note.version if note else 0
    if data.expected_version != version:
        raise DomainError(
            "Заметки изменились в другой вкладке. Текст остался в форме; "
            "открой сохранённую версию в другой вкладке и сравни изменения.",
            409,
        )
    if note is None:
        note = WorkNote(user_id=user.id, item_id=item_id)
        session.add(note)
    note.body, note.next_step = data.body, data.next_step
    note.next_step_minutes = data.next_step_minutes
    note.position = data.position
    note.version = version + 1
    note.updated_at = utc_now()
    session.flush()
    return note


def start_session(
    session: Session,
    user: User,
    item_id: UUID,
    enterprise: bool = False,
    booking_id: UUID | None = None,
) -> FocusSession:
    lock_busyer(session, user)
    item = get_item(session, user, item_id, enterprise, lock=True)
    active = current_session(session, user)
    if active:
        if active.item_id == item.id:
            return active
        raise DomainError("У тебя уже идёт другое занятие. Сначала заверши его.", 409)
    if item.state != "inbox":
        raise DomainError("Сначала верни запись в работу.")
    if session.scalar(
        select(ProjectProgress.item_id).where(
            ProjectProgress.user_id == user.id, ProjectProgress.item_id == item.id
        )
    ):
        raise DomainError("Материал уже пройден. Сначала верни его в работу в подборке.")
    if booking_id:
        block = session.get(TimeBlock, booking_id)
        if block is None or block.owner_id != user.id or block.item_id != item.id:
            raise DomainError("Занятие в плане не найдено.", 404)
        if block.state != "planned" or as_utc(block.starts_at) > utc_now() + timedelta(minutes=1):
            raise DomainError("Выбери незавершённое занятие, которое уже можно начать.")
    focus = FocusSession(
        user_id=user.id,
        item_id=item.id,
        booking_id=booking_id,
        goal=block.step_title if booking_id else "",
        goal_minutes=(
            int((as_utc(block.ends_at) - as_utc(block.starts_at)).total_seconds() // 60)
            if booking_id and block.step_title
            else None
        ),
    )
    session.add(focus)
    session.flush()
    record_event(session, user.id, "focus.started", focus.id)
    return focus


def finish_session(
    session: Session,
    user: User,
    focus_id: UUID,
    data: WorkNoteWrite,
    enterprise: bool = False,
    complete_booking: bool = False,
    complete_step: bool = False,
) -> FocusSession:
    lock_busyer(session, user)
    focus = session.get(FocusSession, focus_id)
    if focus is None or focus.user_id != user.id:
        raise DomainError("Занятие не найдено.", 404)
    get_item(session, user, focus.item_id, enterprise, lock=True)
    # Повтор отправки не меняет ни историю, ни более свежую точку продолжения.
    if focus.finished_at:
        return focus
    if complete_step and focus.goal and data.next_step == focus.goal:
        data = data.model_copy(update={"next_step_minutes": None})
    note = save_note(session, user, focus.item_id, data, enterprise)
    if complete_booking:
        if focus.booking_id is None:
            raise DomainError("Связанное занятие уже убрано из плана.", 409)
        change_block(session, user, focus.booking_id, "complete")
    focus.body, focus.next_step = note.body, note.next_step
    focus.finished_at = utc_now()
    record_event(session, user.id, "focus.finished", focus.id)
    session.flush()
    return focus


def close_current_session(session: Session, user: User) -> None:
    """Закрыть свой таймер после отзыва доступа, не читая и не изменяя чужую запись."""
    lock_busyer(session, user)
    active = current_session(session, user)
    if active:
        note = work_note(session, user, active.item_id)
        if note:
            active.body, active.next_step = note.body, note.next_step
        active.finished_at = utc_now()
        record_event(session, user.id, "focus.finished", active.id)
