"""Старые находки без случайности, повторов каждый день и общего прогресса."""

from datetime import datetime, timedelta

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from busyer.core.errors import DomainError
from busyer.core.time import as_utc, utc_now
from busyer.modules.accounts.models import User
from busyer.modules.library.models import Item
from busyer.modules.planning.models import TimeBlock
from busyer.modules.preferences.service import get_features, get_preferences
from busyer.modules.projects.models import ProjectProgress
from busyer.modules.revisits.models import ItemAttention


def suggestions(
    session: Session, user: User, enterprise: bool = False, limit: int | None = None
) -> list[Item]:
    if not get_features(session)[0].revisits:
        return []
    preferences, _ = get_preferences(session, user.id)
    review_after = timedelta(days=preferences.review_days)
    limit = preferences.review_count if limit is None else limit
    now = utc_now()
    access = Item.owner_id == user.id
    if enterprise:
        access = or_(access, and_(Item.visibility == "shared", ItemAttention.item_id.is_not(None)))
    booked = select(TimeBlock.item_id).where(
        TimeBlock.owner_id == user.id, TimeBlock.state == "planned"
    )
    completed = select(ProjectProgress.item_id).where(ProjectProgress.user_id == user.id)
    eligible = or_(
        and_(ItemAttention.item_id.is_(None), Item.created_at <= now - review_after),
        ItemAttention.next_review_at <= now,
    )
    return list(
        session.scalars(
            select(Item)
            .outerjoin(
                ItemAttention,
                and_(ItemAttention.item_id == Item.id, ItemAttention.user_id == user.id),
            )
            .where(
                access,
                eligible,
                Item.state == "inbox",
                Item.id.not_in(booked),
                Item.id.not_in(completed),
            )
            .order_by(
                ItemAttention.snooze_count.asc().nulls_first(),
                func.coalesce(ItemAttention.next_review_at, Item.created_at),
                Item.id,
            )
            .limit(limit)
        )
    )


def attention(session: Session, user: User, item: Item) -> ItemAttention:
    # Нужна сериализация, потому что страницу могут открыть в двух вкладках.
    from busyer.modules.planning.service import lock_busyer

    lock_busyer(session, user)
    row = session.get(ItemAttention, (user.id, item.id))
    if row is None:
        row = ItemAttention(
            user_id=user.id,
            item_id=item.id,
            snooze_count=0,
            next_review_at=utc_now()
            + timedelta(days=get_preferences(session, user.id)[0].review_days),
        )
        session.add(row)
    return row


def mark_opened(session: Session, user: User, item: Item) -> None:
    if not get_features(session)[0].revisits:
        return
    row = attention(session, user, item)
    row.last_opened_at = utc_now()
    row.next_review_at = row.last_opened_at + timedelta(
        days=get_preferences(session, user.id)[0].review_days
    )
    row.is_snoozed = False


def snooze(session: Session, user: User, item: Item, until: datetime) -> None:
    until = as_utc(until)
    now = utc_now()
    if not now < until <= now + timedelta(days=366):
        raise DomainError("Выбери будущую дату в пределах года.")
    row = attention(session, user, item)
    row.next_review_at = until
    row.is_snoozed = True
    row.snooze_count += 1
