"""Подключение и короткие сессии SQLAlchemy. Схему создаёт Alembic."""

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


def create_db_engine(database_url: str) -> Engine:
    options = (
        {"check_same_thread": False, "isolation_level": None}
        if database_url.startswith("sqlite")
        else {"connect_timeout": 3}
    )
    engine = create_engine(database_url, pool_pre_ping=True, connect_args=options)

    # Личная сборка работает с SQLite; корпоративная — с PostgreSQL.
    if engine.dialect.name == "sqlite":

        @event.listens_for(engine, "connect")
        def enable_foreign_keys(connection, _):
            # Встроенный lower SQLite знает только ASCII; поиск должен учитывать кириллицу.
            connection.create_function(
                "lower",
                1,
                lambda value: str(value).lower() if value is not None else None,
                deterministic=True,
            )
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA busy_timeout=5000")

        @event.listens_for(engine, "begin")
        def begin_sqlite_transaction(connection):
            # SQLite обслуживает одного владельца. Резервируем запись до чтения:
            # SAVEPOINT участвует в откате, а параллельные сохранения ждут друг друга.
            connection.exec_driver_sql("BEGIN IMMEDIATE")

    return engine
