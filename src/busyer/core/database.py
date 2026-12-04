"""Подключение и короткие сессии SQLAlchemy. Схему создаёт Alembic."""

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


def create_db_engine(database_url: str) -> Engine:
    options = (
        {"check_same_thread": False}
        if database_url.startswith("sqlite")
        else {"connect_timeout": 3}
    )
    engine = create_engine(database_url, pool_pre_ping=True, connect_args=options)

    # Личная сборка работает с SQLite; корпоративная — с PostgreSQL.
    if engine.dialect.name == "sqlite":

        @event.listens_for(engine, "connect")
        def enable_foreign_keys(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")

    return engine
