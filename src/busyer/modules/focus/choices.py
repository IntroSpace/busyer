"""Подбор коротких шагов дополняет обычные занятия, не меняя ручной планировщик."""

from dataclasses import dataclass

from sqlalchemy import and_, or_

from busyer.modules.focus.models import WorkNote
from busyer.modules.library.models import Item
from busyer.modules.planning.service import candidate_query


def step_condition():
    return and_(
        Item.kind == "task",
        WorkNote.next_step != "",
        WorkNote.next_step_minutes.is_not(None),
        WorkNote.next_step_minutes >= 5,
        WorkNote.next_step_minutes < Item.estimated_minutes,
    )


@dataclass(frozen=True)
class Choice:
    item: Item
    minutes: int
    step_title: str = ""
    step_version: int | None = None


def available_choices(session, user, enterprise=False, minutes=25, activity="all", item_id=None):
    short = and_(step_condition(), WorkNote.next_step_minutes <= minutes)
    query = (
        candidate_query(user, enterprise, 480, activity)
        .outerjoin(WorkNote, and_(WorkNote.item_id == Item.id, WorkNote.user_id == user.id))
        .where(or_(Item.estimated_minutes <= minutes, short))
        .add_columns(WorkNote)
    )
    if item_id is not None:
        query = query.where(Item.id == item_id)
    choices = []
    for item, note in session.execute(query.limit(3)):
        if (
            item.kind == "task"
            and note
            and note.next_step
            and note.next_step_minutes
            and 5 <= note.next_step_minutes < item.estimated_minutes
            and note.next_step_minutes <= minutes
        ):
            choices.append(Choice(item, note.next_step_minutes, note.next_step, note.version))
        else:
            choices.append(Choice(item, item.estimated_minutes))
    return choices
