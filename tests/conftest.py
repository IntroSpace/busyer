import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from busyer.app import create_app
from busyer.core.config import Settings
from busyer.manage import upgrade_database
from busyer.modules.accounts.schemas import UserCreate
from busyer.modules.accounts.service import create_user


@pytest.fixture
def settings(tmp_path):
    database_url = os.getenv("BUSYER_TEST_DATABASE_URL")
    admin_engine = None
    if database_url:
        # Каждый тест получает свою схему. Рабочие таблицы и данные не затрагиваются.
        admin_engine = create_engine(database_url)
        schema = f"test_{uuid4().hex}"
        with admin_engine.begin() as connection:
            connection.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
        database_url = (
            make_url(database_url)
            .update_query_dict({"options": f"-csearch_path={schema}"})
            .render_as_string(hide_password=False)
        )
    else:
        database_url = f"sqlite:///{tmp_path / 'busyer.db'}"

    yield Settings(
        _env_file=None,
        database_url=database_url,
        allowed_hosts=["testserver"],
        fetch_metadata=False,
        capture_screenshots=False,
    )
    if admin_engine is not None:
        with admin_engine.begin() as connection:
            connection.exec_driver_sql(f'DROP SCHEMA "{schema}" CASCADE')
        admin_engine.dispose()


@pytest.fixture
def app(settings):
    upgrade_database(settings)
    app = create_app(settings)
    yield app
    app.state.engine.dispose()


@pytest.fixture
def client(app):
    with TestClient(app) as client:
        yield client


@pytest.fixture
def enterprise_app(settings):
    if not settings.database_url.startswith("postgresql"):
        pytest.skip("Корпоративные сценарии выполняются с BUSYER_TEST_DATABASE_URL (PostgreSQL)")
    config = settings.model_copy(update={"edition": "enterprise", "secure_cookies": False})
    upgrade_database(config)
    app = create_app(config)
    with app.state.session_factory() as session, session.begin():
        for username, role in [("admin", "admin"), ("alice", "member"), ("bob", "member")]:
            create_user(
                session,
                UserCreate(
                    username=username,
                    name=username.title(),
                    role=role,
                    password="test-password-long",
                ),
            )
    yield app
    app.state.engine.dispose()
