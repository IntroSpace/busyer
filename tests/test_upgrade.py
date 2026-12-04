"""Обновление установленного 2026.0.1 сохраняет записи, ссылки и расписание."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.orm import Session

import busyer
from busyer.core.database import create_db_engine
from busyer.manage import upgrade_database
from busyer.models import Item, TimeBlock


def test_upgrade_preserves_2026_0_1_data(settings):
    config = Config()
    config.set_main_option("script_location", str(Path(busyer.__file__).parent / "migrations"))
    config.attributes["database_url"] = settings.database_url
    command.upgrade(config, "2026_0_1")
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
        upgrade_database(settings)
        with Session(engine) as session:
            item = session.get(Item, item_id)
            assert item.title == "Моя старая ссылка" and item.note == "Важный контекст"
            assert item.resource.url == "https://example.org" and item.project_entry is None
            assert item.resource.description == ""
            assert session.get(TimeBlock, block_id).item_id == item_id
    finally:
        engine.dispose()
