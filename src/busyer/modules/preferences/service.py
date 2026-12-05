"""Настройки сохраняются атомарно; версии защищают от перезаписи другой вкладкой."""

from datetime import timedelta

from sqlalchemy import select, update

from busyer.core.audit import record_event
from busyer.core.errors import DomainError
from busyer.core.time import as_utc
from busyer.modules.preferences.models import UserPreferences, WorkspaceFeatures
from busyer.modules.preferences.schemas import NAVIGATION, Features, Preferences


def get_preferences(session, user_id) -> tuple[Preferences, int]:
    row = session.get(UserPreferences, user_id)
    return (Preferences.model_validate(row.values), row.version) if row else (Preferences(), 0)


def get_features(session) -> tuple[Features, int]:
    row = session.get(WorkspaceFeatures, 1)
    return (
        (Features(previews=row.previews, revisits=row.revisits), row.version)
        if row
        else (Features(), 0)
    )


def navigation(preferences: Preferences, features: Features) -> list[dict]:
    return [
        {
            "key": key,
            "label": NAVIGATION[key][0],
            "href": NAVIGATION[key][1],
            "icon": NAVIGATION[key][2],
        }
        for key in preferences.nav_order
        if key not in preferences.hidden_sections and (key != "revisit" or features.revisits)
    ]


def save_preferences(session, user, values: Preferences, expected_version: int) -> None:
    from busyer.modules.planning.service import lock_busyer
    from busyer.modules.revisits.models import ItemAttention

    lock_busyer(session, user)
    row = session.get(UserPreferences, user.id, populate_existing=True)
    old = Preferences.model_validate(row.values) if row else Preferences()
    if expected_version != (row.version if row else 0):
        raise DomainError(
            "Настройки изменились в другой вкладке. Обнови страницу и сравни выбор.", 409
        )
    if row:
        row.values = values.model_dump()
        row.version += 1
    else:
        session.add(UserPreferences(user_id=user.id, values=values.model_dump(), version=1))
    if old.review_days != values.review_days:
        # Явное «Отложить до даты» сохраняется, обычное возвращение следует новому интервалу.
        rows = session.scalars(
            select(ItemAttention).where(
                ItemAttention.user_id == user.id, ItemAttention.is_snoozed.is_(False)
            )
        )
        for attention in rows:
            if attention.last_opened_at:
                attention.next_review_at = as_utc(attention.last_opened_at) + timedelta(
                    days=values.review_days
                )
    record_event(session, user.id, "preferences.updated", user.id)


def save_features(session, user, values: Features, expected_version: int, edition: str) -> None:
    if edition == "enterprise" and user.role != "admin":
        raise DomainError("Функциями установки управляет администратор.", 403)
    # Строка создаётся миграцией и сериализует изменения разных администраторов.
    if session.get_bind().dialect.name == "sqlite":
        session.execute(update(WorkspaceFeatures).where(WorkspaceFeatures.id == 1).values(id=1))
    row = session.scalar(
        select(WorkspaceFeatures)
        .where(WorkspaceFeatures.id == 1)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if row is None:
        raise DomainError("Настройки установки не подготовлены. Выполни миграции.", 503)
    if expected_version != row.version:
        raise DomainError("Функции изменил другой администратор. Обнови страницу.", 409)
    row.previews, row.revisits = values.previews, values.revisits
    row.version += 1
    record_event(session, user.id, "features.updated", user.id)
