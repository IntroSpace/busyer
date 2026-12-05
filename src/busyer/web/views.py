"""Только представление: шаблоны, сообщения валидации, CSRF и форматирование."""

import secrets
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from fastapi import HTTPException, Request
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from busyer import __version__
from busyer.core.time import as_utc, utc_now
from busyer.modules.preferences.schemas import Features, Preferences
from busyer.modules.preferences.service import navigation

WEB_DIR = Path(__file__).parent
templates = Jinja2Templates(directory=str(WEB_DIR / "templates"))
KIND_LABELS = {"resource": "Ссылка", "note": "Заметка", "idea": "Идея", "task": "Задача"}
STATE_LABELS = {"inbox": "В работе", "done": "Завершено", "archived": "Архив"}


def format_date(value: datetime, timezone: str) -> str:
    return as_utc(value).astimezone(ZoneInfo(timezone)).strftime("%d.%m.%Y, %H:%M")


def local_time(value: datetime, timezone: str) -> str:
    return as_utc(value).astimezone(ZoneInfo(timezone)).strftime("%H:%M")


def plural_ru(count: int, one: str, few: str, many: str) -> str:
    if count % 10 == 1 and count % 100 != 11:
        return one
    if count % 10 in (2, 3, 4) and count % 100 not in (12, 13, 14):
        return few
    return many


templates.env.filters.update(
    local_date=format_date,
    local_time=local_time,
    plural_ru=plural_ru,
    utc_iso=lambda value: as_utc(value).isoformat(),
)
templates.env.globals.update(
    app_version=__version__,
    audit_labels={
        "user.created": "Создан пользователь",
        "user.updated": "Изменён доступ пользователя",
        "user.password_changed": "Изменён пароль",
        "user.login": "Вход в пространство",
        "item.created": "Создана запись",
        "checklist.updated": "Изменены шаги задачи",
        "item.updated": "Изменена запись",
        "item.inbox": "Запись возвращена в работу",
        "item.done": "Запись завершена",
        "item.archived": "Запись отправлена в архив",
        "item.archive_undone": "Архивирование отменено",
        "window.created": "Добавлено свободное окно",
        "window.removed": "Убрано свободное окно",
        "block.created": "Запланировано занятие",
        "block.complete": "Завершено занятие",
        "block.cancel": "Отменено занятие",
        "focus.started": "Начато личное занятие",
        "focus.finished": "Закончено личное занятие",
        "preferences.updated": "Изменены личные настройки",
        "features.updated": "Изменены функции установки",
        "project.saved": "Сохранён проект",
        "project.progress": "Изменён личный прогресс",
        "project.archived": "Проект отправлен в архив",
        "project.restored": "Проект восстановлен",
    },
    kind_labels=KIND_LABELS,
    state_labels=STATE_LABELS,
    asset_version=lambda name: (WEB_DIR / "static" / name).stat().st_mtime_ns,
)


def validate_csrf(request: Request, token: str) -> None:
    origin = request.headers.get("origin")
    if origin and (
        urlsplit(origin).netloc != request.url.netloc
        or urlsplit(origin).scheme != request.url.scheme
    ):
        raise HTTPException(403, "Запрос пришёл с другого сайта.")
    expected = getattr(request.state, "csrf_token", None) or request.cookies.get("busyer_csrf", "")
    if not expected or not token or not secrets.compare_digest(expected, token):
        raise HTTPException(403, "Форма устарела. Обнови страницу и попробуй ещё раз.")


def validation_message(error: ValidationError) -> str:
    messages = []
    for issue in error.errors():
        field = ".".join(str(part) for part in issue["loc"])
        messages.append(f"{field}: {issue['msg']}" if field else issue["msg"])
    return " · ".join(messages)


def render(request: Request, name: str, *, status_code: int = 200, **context):
    settings = getattr(request.state, "settings", request.app.state.settings)
    preferences = context.pop("preferences", getattr(request.state, "preferences", Preferences()))
    features = getattr(request.state, "features", Features())
    user = context.pop("user", getattr(request.state, "user", None))
    login_token = getattr(request.state, "csrf_token", None)
    csrf = login_token or request.cookies.get("busyer_csrf") or secrets.token_urlsafe(32)
    timezone = user.timezone if user else settings.timezone
    today = utc_now().astimezone(ZoneInfo(timezone)).date()
    response = templates.TemplateResponse(
        request=request,
        name=name,
        status_code=status_code,
        context={
            "settings": settings,
            "preferences": preferences,
            "features": features,
            "navigation": navigation(preferences, features),
            "user": user,
            "enterprise": settings.edition == "enterprise",
            "csrf_token": csrf,
            "timezone": timezone,
            "today": today,
            "active_page": "library",
            **context,
        },
    )
    response.set_cookie(
        "busyer_csrf", csrf, httponly=True, samesite="strict", secure=settings.secure_cookies
    )
    response.headers["Cache-Control"] = "no-store"
    return response
