"""Вложенное сохранение не должно фиксировать внешнюю транзакцию SQLite."""

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from busyer.core.database import create_db_engine
from busyer.manage import upgrade_database
from busyer.models import Item, User
from busyer.modules.library.schemas import ItemWrite
from busyer.modules.library.service import write_item


def test_savepoint_is_rolled_back_with_request(settings):
    upgrade_database(settings)
    engine = create_db_engine(settings.database_url)
    try:
        with pytest.raises(ValueError), Session(engine) as session, session.begin():
            user = session.get(User, settings.owner_id)
            write_item(session, user, ItemWrite(title="Отменённая запись"))
            raise ValueError("Запрос не завершён")
        with Session(engine) as session:
            assert session.scalar(select(Item)) is None
    finally:
        engine.dispose()
