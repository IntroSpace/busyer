"""Отдельная Personal-установка с примерами для скриншотов документации."""

import argparse
import tempfile
from datetime import UTC, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import uvicorn
from sqlalchemy.orm import Session

from busyer.app import create_app
from busyer.core.config import Settings
from busyer.core.database import create_db_engine
from busyer.manage import upgrade_database
from busyer.modules.accounts.models import User
from busyer.modules.checklists.schemas import ChecklistChange
from busyer.modules.checklists.service import change_checklist
from busyer.modules.focus.schemas import WorkNoteWrite
from busyer.modules.focus.service import save_note
from busyer.modules.library.schemas import ItemWrite
from busyer.modules.library.service import change_state, write_item
from busyer.modules.planning.schemas import WindowCreate
from busyer.modules.planning.service import add_window, book_item
from busyer.modules.projects.schemas import ProjectWrite
from busyer.modules.projects.service import write_project

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site-screenshot", type=Path, help="Готовый JPEG публичной статьи Хабра")
    args = parser.parse_args()
    # Каждый запуск создаёт новую БД, не читает .env и не использует рабочие данные.
    previews = ROOT / ".local" / "screenshots"
    previews.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="preview-", dir=previews))
    settings = Settings(
        _env_file=None,
        edition="personal",
        fetch_metadata=False,
        database_url=f"sqlite:///{directory / 'busyer.db'}",
        host="127.0.0.1",
        port=18070,
        timezone="Europe/Moscow",
        allowed_hosts=["localhost", "127.0.0.1"],
    )
    upgrade_database(settings)
    zone = ZoneInfo(settings.timezone)
    now = datetime.now(zone)
    day = now.date() + timedelta(days=1)
    examples = [
        ItemWrite(
            kind="resource",
            title="Как Python видит твой код: знакомство с AST",
            url="https://docs.python.org/3/library/ast.html",
            note=(
                "Хочу построить небольшую карту зависимостей Busyer.\n\n"
                "За 25 минут: прочитать про ast.parse и ast.walk, "
                "найти импорты в одном модуле.\n"
                "Результат: первый скрипт со списком связей между модулями."
            ),
            estimated_minutes=25,
            priority=2,
        ),
        ItemWrite(
            kind="task",
            title="Добавить быстрый захват идей через CLI",
            note="Начать с команды busyer add: название, тип записи и пара слов о контексте.",
            estimated_minutes=45,
            priority=2,
            due_date=day + timedelta(days=2),
        ),
        ItemWrite(
            kind="idea",
            title="15 минут на маленький эксперимент",
            note=(
                "Проверить одну гипотезу и записать результат, "
                "пока появилась свободная четверть часа."
            ),
            estimated_minutes=15,
        ),
        ItemWrite(
            kind="note",
            title="Ритуал пятницы: разобрать сохранённое",
            note=(
                "Выбрать одну находку на выходные. "
                "Остальное спокойно оставить на потом или в архиве."
            ),
            estimated_minutes=10,
        ),
    ]
    engine = create_db_engine(settings.database_url)
    try:
        with Session(engine) as session, session.begin():
            user = session.get(User, settings.owner_id)
            project = write_project(
                session,
                user,
                ProjectWrite(
                    title="Карта Python-проекта",
                    description="Разобраться с AST и собрать первый граф зависимостей Busyer.",
                ),
            )
            items = []
            for index, data in enumerate(examples):
                data.project_id = project.id
                item = write_item(session, user, data).item
                item.created_at = now.astimezone(UTC) - timedelta(hours=index + 1)
                items.append(item)
            source = items[0]
            if args.site_screenshot:
                image = args.site_screenshot.read_bytes()
                if not image.startswith(b"\xff\xd8") or len(image) > 384 * 1024:
                    parser.error("Нужен JPEG до 384 КиБ")
                article = write_item(
                    session,
                    user,
                    ItemWrite(
                        kind="resource",
                        title="Путь IT‑шника в английский / Хабр",
                        url="https://habr.com/ru/companies/timeweb/articles/1090138/",
                        note="Выбрать один инструмент для английского и попробовать его на неделе.",
                        estimated_minutes=15,
                        priority=2,
                    ),
                ).item
                article.resource.screenshot_image = image
                article.resource.screenshot_created_at = now.astimezone(UTC)
                article.resource.screenshot_checked_at = now.astimezone(UTC)
                source = article
            task = write_item(
                session,
                user,
                ItemWrite(
                    kind="task",
                    title="Пересказать техническую статью на английском",
                    note=(
                        "Выбрать один раздел документации Python и объяснить его своими словами. "
                        "Исходная статья — в связанной записи."
                    ),
                    estimated_minutes=25,
                    source_item_id=source.id,
                ),
            ).item
            for version, title in enumerate(
                [
                    "Прочитать раздел про очереди",
                    "Объяснить пример своими словами",
                    "Записать вывод и следующий эксперимент",
                ]
            ):
                checklist = change_checklist(
                    session,
                    user,
                    task.id,
                    ChecklistChange(operation="add", expected_version=version, title=title),
                )
            change_checklist(
                session,
                user,
                task.id,
                ChecklistChange(
                    operation="toggle",
                    expected_version=3,
                    entry_id=checklist.entries[1]["id"],
                    done=True,
                ),
            )
            save_note(
                session,
                user,
                task.id,
                WorkNoteWrite(
                    expected_version=0,
                    body=(
                        "Разобрал пример с очередью. Хочу проверить, "
                        "как меняется поведение при ограничении размера."
                    ),
                    next_step="Сравнить очереди с разным maxsize",
                    next_step_minutes=15,
                    position="Документация: раздел «Очереди», пример 3",
                ),
            )
            forgotten = write_item(
                session,
                user,
                ItemWrite(
                    kind="idea",
                    title="Личная лаборатория Docker",
                    note=(
                        "Собрать стенд, на котором удобно пробовать сетевые политики "
                        "и ограничения контейнеров."
                    ),
                    estimated_minutes=25,
                ),
            ).item
            forgotten.created_at = now.astimezone(UTC) - timedelta(days=30)
            for title, state in [
                ("Запустить Busyer из опубликованного образа", "done"),
                ("Разобраться с резервной копией SQLite", "done"),
                ("Сравнить инструменты для заметок", "archived"),
            ]:
                item = write_item(session, user, ItemWrite(kind="task", title=title)).item
                change_state(session, user, item, state)
            window = add_window(
                session,
                user,
                WindowCreate(
                    starts_at=datetime.combine(day, time(18), zone),
                    ends_at=datetime.combine(day, time(19, 30), zone),
                ),
            )
            for item in items[:2]:
                book_item(session, user, window.id, item.id)
            add_window(
                session,
                user,
                WindowCreate(
                    starts_at=datetime.combine(day, time(20, 30), zone),
                    ends_at=datetime.combine(day, time(21), zone),
                ),
            )
    finally:
        engine.dispose()
    print(f"Демонстрационная БД: {directory / 'busyer.db'}", flush=True)
    print(f"Библиотека: http://127.0.0.1:{settings.port}/", flush=True)
    print(f"План дня: http://127.0.0.1:{settings.port}/plan?day={day}", flush=True)
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port)


if __name__ == "__main__":
    main()
