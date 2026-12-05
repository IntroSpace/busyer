"""Палитра ищет только доступные записи и не расширяет права разделов."""

from fastapi import APIRouter, Query, Request
from sqlalchemy import or_, select

from busyer.modules.library.models import Item
from busyer.modules.preferences.service import navigation
from busyer.modules.projects.models import Project
from busyer.web.dependencies import AppSettings, CurrentUser, DbSession

router = APIRouter()


@router.get("/api/v1/commands", tags=["workspace"])
def command_search(
    request: Request,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
    q: str = Query(default="", max_length=200),
):
    enterprise = settings.edition == "enterprise"
    commands = [
        {"title": f"Создать {label}", "url": f"/items/new?kind={kind}", "detail": "Действие"}
        for kind, label in [
            ("task", "задачу"),
            ("resource", "ссылку"),
            ("note", "заметку"),
            ("idea", "идею"),
        ]
    ]
    commands += [
        {"title": entry["label"], "url": entry["href"], "detail": "Раздел"}
        for entry in navigation(request.state.preferences, request.state.features)
    ]
    commands.append({"title": "Настройки", "url": "/settings", "detail": "Раздел"})
    if enterprise:
        commands += [
            {"title": "Общее пространство", "url": "/?scope=shared", "detail": "Раздел"},
            {"title": "Аккаунт", "url": "/account", "detail": "Раздел"},
        ]
        if user.role == "admin":
            commands.append({"title": "Пользователи", "url": "/admin", "detail": "Управление"})
    term = q.strip()
    commands = [entry for entry in commands if term.casefold() in entry["title"].casefold()]
    access = Item.owner_id == user.id
    project_access = Project.owner_id == user.id
    if enterprise:
        access = or_(access, Item.visibility == "shared", user.role == "admin")
        project_access = or_(project_access, Project.visibility == "shared", user.role == "admin")
    items = select(Item).where(access)
    projects = select(Project).where(project_access, Project.archived.is_(False))
    if term:
        items = items.where(
            or_(
                Item.title.icontains(term, autoescape=True),
                Item.note.icontains(term, autoescape=True),
            )
        )
        projects = projects.where(Project.title.icontains(term, autoescape=True))
    else:
        items = items.where(Item.state == "inbox")
    states = {"inbox": "В работе", "done": "Завершено", "archived": "Архив"}
    return {
        "commands": commands,
        "items": [
            {
                "title": item.title,
                "url": f"/items/{item.id}",
                "detail": f"Запись · {states[item.state]}",
            }
            for item in session.scalars(items.order_by(Item.updated_at.desc(), Item.id).limit(6))
        ],
        "projects": [
            {"title": project.title, "url": f"/projects/{project.id}", "detail": "Проект"}
            for project in session.scalars(
                projects.order_by(Project.created_at.desc(), Project.id).limit(4)
            )
        ],
    }
