"""Служебные команды: миграции, запуск, примеры и первый администратор."""

import argparse
import getpass
import sys
from pathlib import Path

import uvicorn
from alembic import command
from alembic.config import Config
from sqlalchemy.orm import Session

from busyer import __version__, models  # noqa: F401
from busyer.core.config import Settings
from busyer.core.database import create_db_engine
from busyer.modules.accounts.models import User
from busyer.modules.library.schemas import ResourceCreate
from busyer.modules.library.service import save_resource


def upgrade_database(settings: Settings) -> None:
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).parent / "migrations"))
    config.attributes["database_url"] = settings.database_url
    command.upgrade(config, "head")
    engine = create_db_engine(settings.database_url)
    try:
        with Session(engine) as session, session.begin():
            if settings.edition == "personal" and session.get(User, settings.owner_id) is None:
                session.add(
                    User(id=settings.owner_id, name="Моё пространство", timezone=settings.timezone)
                )
            elif settings.edition == "personal":
                session.get(User, settings.owner_id).timezone = settings.timezone
    finally:
        engine.dispose()


def seed_demo(settings: Settings) -> None:
    if settings.edition != "personal":
        raise SystemExit(
            "Примеры предназначены для личной сборки; рабочие записи компании создаются через сайт."
        )
    examples = [
        (
            "https://docs.python.org/3/library/ast.html",
            "Как Python видит твой код",
            "Вернуться к AST, когда начну делать карту зависимостей.",
        ),
        (
            "https://fastapi.tiangolo.com/",
            "FastAPI: документация",
            "Сохранить рядом с проектом. Особенно интересны шаблоны и зависимости.",
        ),
        (
            "https://github.com/karakeep-app/karakeep",
            "Karakeep — идеи для личной библиотеки",
            "Посмотреть, как организованы карточки материалов и быстрое сохранение.",
        ),
        (
            "https://htmx.org/docs/",
            "Немного интерактивности с HTMX",
            "Возможный следующий шаг для обновления списка без перезагрузки.",
        ),
    ]
    engine = create_db_engine(settings.database_url)
    try:
        with Session(engine) as session, session.begin():
            for url, title, note in examples:
                save_resource(
                    session, settings.owner_id, ResourceCreate(url=url, title=title, note=note)
                )
    finally:
        engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Busyer")
    parser.add_argument("--version", action="version", version=f"Busyer {__version__}")
    parser.add_argument("command", choices=["init-db", "run", "seed-demo", "create-admin"])
    parser.add_argument("--reload", action="store_true", help="Перезапускать при изменении кода")
    parser.add_argument("--username", help="Логин первого администратора")
    parser.add_argument("--name", default="Администратор", help="Отображаемое имя")
    parser.add_argument("--password-stdin", action="store_true", help="Читать пароль из stdin")
    args = parser.parse_args()
    settings = Settings()

    if args.command == "init-db":
        upgrade_database(settings)
        print("Миграции применены, локальный владелец подготовлен.")
    elif args.command == "seed-demo":
        seed_demo(settings)
        print("Примеры добавлены. Повторный запуск не создаёт дубли.")
    elif args.command == "create-admin":
        from pydantic import ValidationError
        from sqlalchemy import select

        from busyer.core.errors import DomainError
        from busyer.modules.accounts.schemas import UserCreate
        from busyer.modules.accounts.service import create_user

        if settings.edition != "enterprise" or not args.username:
            parser.error("create-admin доступен в enterprise и требует --username")
        password = (
            sys.stdin.readline().rstrip("\r\n")
            if args.password_stdin
            else getpass.getpass("Пароль (12–128 символов): ")
        )
        engine = create_db_engine(settings.database_url)
        try:
            with Session(engine) as session, session.begin():
                if session.scalar(
                    select(User.id).where(User.role == "admin", User.is_active.is_(True))
                ):
                    raise SystemExit(
                        "Администратор уже создан. Новых пользователей добавляй через админку."
                    )
                try:
                    create_user(
                        session,
                        UserCreate(
                            username=args.username,
                            name=args.name,
                            password=password,
                            role="admin",
                            timezone=settings.timezone,
                        ),
                    )
                except (ValidationError, DomainError):
                    raise SystemExit(
                        "Проверь логин (латиница, 3–40 символов) и длину пароля (12–128)."
                    ) from None
            print("Администратор создан. Войди через /login.")
        finally:
            engine.dispose()
    else:
        uvicorn.run(
            "busyer.app:create_app",
            factory=True,
            host=settings.host,
            port=settings.port,
            reload=args.reload,
        )
