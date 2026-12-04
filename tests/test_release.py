import tomllib
from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect

import busyer
from busyer.core.database import Base, create_db_engine
from busyer.manage import upgrade_database


def test_release_identity(client):
    version = tomllib.loads((Path(__file__).parents[1] / "pyproject.toml").read_text())["project"][
        "version"
    ]
    info = client.get("/openapi.json").json()["info"]
    assert info["title"] == "Busyer"
    assert info["version"] == busyer.__version__ == version
    assert f"Busyer {version}" in client.get("/").text
    assert "Busyer" in client.get("/static/favicon.svg").text


def test_initial_schema_matches_models(settings):
    # Повторный init-db безопасен; миграция и ORM должны описывать одну схему.
    upgrade_database(settings)
    upgrade_database(settings)
    engine = create_db_engine(settings.database_url)
    try:
        with engine.connect() as connection:
            context = MigrationContext.configure(connection)
            config = Config()
            config.set_main_option(
                "script_location", str(Path(busyer.__file__).parent / "migrations")
            )
            assert (
                context.get_current_revision()
                == ScriptDirectory.from_config(config).get_current_head()
            )
            assert compare_metadata(context, Base.metadata) == []
    finally:
        engine.dispose()


def test_initial_schema_can_be_recreated(settings):
    # Fixture даёт отдельную тестовую базу или схему PostgreSQL.
    upgrade_database(settings)
    config = Config()
    config.set_main_option("script_location", str(Path(busyer.__file__).parent / "migrations"))
    config.attributes["database_url"] = settings.database_url
    command.downgrade(config, "base")
    engine = create_db_engine(settings.database_url)
    try:
        assert inspect(engine).get_table_names() == ["alembic_version"]
    finally:
        engine.dispose()
    upgrade_database(settings)
