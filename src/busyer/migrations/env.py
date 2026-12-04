"""Alembic использует те же настройки и модели, что и приложение."""

from alembic import context

from busyer import models  # noqa: F401
from busyer.core.config import Settings
from busyer.core.database import Base, create_db_engine

config = context.config
database_url = config.attributes.get("database_url") or Settings().database_url

if context.is_offline_mode():
    context.configure(url=database_url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_db_engine(database_url)
    try:
        with engine.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=Base.metadata,
                render_as_batch=engine.dialect.name == "sqlite",
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()
