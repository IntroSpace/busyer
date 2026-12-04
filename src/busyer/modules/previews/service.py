"""Фоновое обогащение с короткими транзакциями до и после сети."""

import http.client
from urllib.parse import unquote, urlsplit

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from busyer.core.database import create_db_engine
from busyer.core.time import utc_now
from busyer.modules.library.models import Item
from busyer.modules.previews.fetcher import fetch_preview


def enrich_item(database_url, item_id, force=False):
    engine = create_db_engine(database_url)
    try:
        with Session(engine) as session:
            item = session.scalar(
                select(Item).options(joinedload(Item.resource)).where(Item.id == item_id)
            )
            if not item or not item.resource or (item.resource.metadata_checked_at and not force):
                return
            url = item.resource.url
        preview, error = None, None
        try:
            preview = fetch_preview(url)
        except (OSError, ValueError, LookupError, http.client.HTTPException, TimeoutError):
            error = "Превью недоступно. Ссылка сохранена, можно попробовать обновить позже."
        with Session(engine) as session, session.begin():
            item = session.scalar(
                select(Item)
                .options(joinedload(Item.resource))
                .where(Item.id == item_id)
                .with_for_update(of=Item)
            )
            if not item or not item.resource or item.resource.url != url:
                return
            resource = item.resource
            resource.metadata_checked_at = utc_now()
            resource.metadata_error = error
            if preview:
                resource.page_title = preview.title
                resource.description = preview.description
                resource.preview_image, resource.preview_content_type = (
                    preview.image,
                    preview.image_type,
                )
                parts = urlsplit(url)
                fallback = unquote((parts.hostname or "") + parts.path.rstrip("/"))[:300]
                if preview.title and item.title == fallback:
                    item.title = preview.title
    finally:
        engine.dispose()


def schedule_preview(tasks, settings, result):
    if settings.fetch_metadata and result.item.resource:
        tasks.add_task(enrich_item, settings.database_url, result.item.id)
