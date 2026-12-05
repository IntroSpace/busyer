"""Обновление опубликованных версий сохраняет записи, ссылки и расписание."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.orm import Session

import busyer
from busyer.core.database import create_db_engine
from busyer.manage import upgrade_database
from busyer.models import Item, ItemAttention, TimeBlock, WorkspaceFeatures


@pytest.mark.parametrize(
    "revision", ["2026_0_1", "2026_1_0_previews", "2026_1_1_archive_undo"]
)
def test_upgrade_preserves_published_data(settings, revision):
    config = Config()
    config.set_main_option("script_location", str(Path(busyer.__file__).parent / "migrations"))
    config.attributes["database_url"] = settings.database_url
    command.upgrade(config, revision)
    item_id, window_id, block_id = uuid4(), uuid4(), uuid4()
    start = datetime.now(UTC) + timedelta(days=1)
    engine = create_db_engine(settings.database_url)
    try:
        with engine.begin() as connection:
            connection.execute(
                text("INSERT INTO users (id,name,timezone) VALUES (:id,:name,:tz)"),
                {"id": settings.owner_id.hex, "name": "Владелец", "tz": "Europe/Moscow"},
            )
            connection.execute(
                text("""INSERT INTO items
                (id,owner_id,kind,title,note) VALUES (:id,:owner,'resource',:title,:note)"""),
                {
                    "id": item_id.hex,
                    "owner": settings.owner_id.hex,
                    "title": "Моя старая ссылка",
                    "note": "Важный контекст",
                },
            )
            connection.execute(
                text("""INSERT INTO resource_details
                (item_id,owner_id,url,normalized_url,domain)
                VALUES (:id,:owner,'https://example.org','https://example.org','example.org')"""),
                {"id": item_id.hex, "owner": settings.owner_id.hex},
            )
            connection.execute(
                text("""INSERT INTO availability_windows
                (id,owner_id,starts_at,ends_at) VALUES (:id,:owner,:start,:end)"""),
                {
                    "id": window_id.hex,
                    "owner": settings.owner_id.hex,
                    "start": start.isoformat(" "),
                    "end": (start + timedelta(hours=1)).isoformat(" "),
                },
            )
            connection.execute(
                text("""INSERT INTO time_blocks
                (id,owner_id,window_id,item_id,starts_at,ends_at)
                VALUES (:id,:owner,:window,:item,:start,:end)"""),
                {
                    "id": block_id.hex,
                    "owner": settings.owner_id.hex,
                    "window": window_id.hex,
                    "item": item_id.hex,
                    "start": start.isoformat(" "),
                    "end": (start + timedelta(minutes=25)).isoformat(" "),
                },
            )
            if revision == "2026_1_1_archive_undo":
                connection.execute(
                    text("""UPDATE resource_details SET screenshot_image = :image
                    WHERE item_id = :id"""),
                    {"id": item_id.hex, "image": b"saved-screenshot"},
                )
                connection.execute(
                    text("""INSERT INTO item_attention
                    (user_id,item_id,last_opened_at,next_review_at,snooze_count)
                    VALUES (:owner,:item,:opened,:next,2)"""),
                    {
                        "owner": settings.owner_id.hex,
                        "item": item_id.hex,
                        "opened": start.isoformat(" "),
                        "next": (start + timedelta(days=30)).isoformat(" "),
                    },
                )
        upgrade_database(settings)
        with Session(engine) as session:
            item = session.get(Item, item_id)
            assert item.title == "Моя старая ссылка" and item.note == "Важный контекст"
            assert item.resource.url == "https://example.org" and item.project_entry is None
            assert item.resource.description == ""
            assert session.get(TimeBlock, block_id).item_id == item_id
            features = session.get(WorkspaceFeatures, 1)
            assert features.previews and features.revisits and features.version == 1
            if revision == "2026_1_1_archive_undo":
                assert item.resource.screenshot_image == b"saved-screenshot"
                attention = session.get(ItemAttention, (settings.owner_id, item_id))
                assert attention.is_snoozed and attention.snooze_count == 2
                assert attention.next_review_at.date() == (start + timedelta(days=30)).date()
    finally:
        engine.dispose()
