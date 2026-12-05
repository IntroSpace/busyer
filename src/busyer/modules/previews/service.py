"""Фоновое обогащение: короткие транзакции до и после сети и браузерного рендера."""

import http.client
from urllib.parse import unquote, urlsplit

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from busyer.core.database import create_db_engine
from busyer.core.time import utc_now
from busyer.modules.library.models import Item
from busyer.modules.preferences.service import get_features
from busyer.modules.previews.fetcher import fetch_preview
from busyer.modules.previews.screenshots import capture_screenshot


def current_item(session, item_id, url):
    item = session.scalar(
        select(Item)
        .options(joinedload(Item.resource))
        .where(Item.id == item_id)
        .with_for_update(of=Item)
    )
    # Пока шла загрузка, пользователь мог изменить адрес или удалить запись.
    return item if item and item.resource and item.resource.url == url else None


def enrich_item(database_url, item_id, force=False, screenshots=False):
    engine = create_db_engine(database_url)
    try:
        with Session(engine) as session, session.begin():
            if not get_features(session)[0].previews:
                return
            item = session.scalar(
                select(Item).options(joinedload(Item.resource)).where(Item.id == item_id)
            )
            if not item or not item.resource:
                return
            url = item.resource.url
            need_metadata = force or not item.resource.metadata_checked_at
            need_screenshot = screenshots and (force or not item.resource.screenshot_checked_at)
            if need_screenshot:
                # Отмечаем начало до сети. Старый снимок остаётся доступен при обновлении.
                item.resource.screenshot_checked_at = utc_now()
                item.resource.screenshot_error = None

        if need_metadata:
            preview, error = None, None
            try:
                preview = fetch_preview(url)
            except (OSError, ValueError, LookupError, http.client.HTTPException):
                error = "Превью недоступно. Ссылка сохранена, можно обновить позже."
            with Session(engine) as session, session.begin():
                item = current_item(session, item_id, url)
                if item is None:
                    return
                resource = item.resource
                resource.metadata_checked_at = utc_now()
                resource.metadata_error = error
                if preview:
                    resource.page_title = preview.title
                    resource.description = preview.description
                    resource.preview_image = preview.image
                    resource.preview_content_type = preview.image_type
                    parts = urlsplit(url)
                    fallback = unquote((parts.hostname or "") + parts.path.rstrip("/"))[:300]
                    if preview.title and item.title == fallback:
                        item.title = preview.title

        if need_screenshot:
            image, error = None, None
            try:
                image = capture_screenshot(url)
            except (OSError, ValueError, LookupError, http.client.HTTPException) as problem:
                error = str(problem)[:200] or "Снимок недоступен. Попробуй обновить превью позже."
            with Session(engine) as session, session.begin():
                item = current_item(session, item_id, url)
                if item is None:
                    return
                resource = item.resource
                resource.screenshot_checked_at = utc_now()
                resource.screenshot_error = error
                if image:
                    resource.screenshot_image = image
                    resource.screenshot_created_at = utc_now()
    finally:
        engine.dispose()


def schedule_preview(tasks, settings, result):
    if settings.fetch_metadata and result.item.resource:
        tasks.add_task(
            enrich_item,
            settings.database_url,
            result.item.id,
            screenshots=settings.capture_screenshots,
        )
