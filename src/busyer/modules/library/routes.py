from typing import Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Query, Request
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from busyer.core.errors import DomainError
from busyer.modules.accounts.models import User
from busyer.modules.library.models import Item
from busyer.modules.library.schemas import ItemList, ItemRead, ItemSaved, ItemWrite
from busyer.modules.library.service import (
    can_edit,
    change_state,
    get_item,
    item_to_schema,
    search_items,
    visible_query,
    write_item,
)
from busyer.modules.library.undo import archive_with_undo, undo_archive
from busyer.modules.previews.service import schedule_preview
from busyer.modules.projects.service import editable as project_editable
from busyer.modules.projects.service import get_project, list_projects
from busyer.modules.revisits.service import suggestions
from busyer.web.dependencies import (
    ApiWriter,
    AppSettings,
    CurrentUser,
    DbSession,
    FormData,
)
from busyer.web.views import render, validate_csrf, validation_message

router = APIRouter()
Scope = Literal["mine", "shared", "all"]
KindFilter = Literal["all", "resource", "note", "idea", "task"]
StateFilter = Literal["inbox", "done", "archived"]


def item_values(item: Item) -> dict:
    return {
        "project_id": str(item.project_entry.project_id) if item.project_entry else "",
        "kind": item.kind,
        "title": item.title,
        "note": item.note,
        "url": item.resource.url if item.resource else "",
        "estimated_minutes": item.estimated_minutes,
        "priority": item.priority,
        "activity": item.activity,
        "due_date": item.due_date.isoformat() if item.due_date else "",
        "visibility": item.visibility,
    }


def project_choices(session, user, settings, owner_id=None):
    enterprise = settings.edition == "enterprise"
    return [
        p
        for p in (
            list_projects(session, user, enterprise)
            + list_projects(session, user, enterprise, archived=True)
        )
        if p.owner_id == (owner_id or user.id) and project_editable(user, p, enterprise)
    ]


@router.get("/", include_in_schema=False)
@router.get("/library", include_in_schema=False)
def library(
    request: Request,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
    scope: Scope = "mine",
    kind: KindFilter = "all",
    state: StateFilter = "inbox",
    q: str = Query(default="", max_length=200),
    page: int = Query(default=1, ge=1),
):
    if request.url.path == "/" and not request.url.query:
        from busyer.modules.preferences.schemas import NAVIGATION

        start = request.state.preferences.start_page
        if start != "library":
            return RedirectResponse(NAVIGATION[start][1], 303)
    enterprise = settings.edition == "enterprise"
    result = search_items(
        session,
        user,
        enterprise=enterprise,
        scope=scope,
        kind=kind,
        state=state,
        q=q,
        page=page,
        page_size=settings.page_size,
    )
    base = visible_query(user, scope, enterprise).subquery()
    counts = dict(session.execute(select(base.c.state, func.count()).group_by(base.c.state)).all())
    owner_ids = {item.owner_id for item in result.items}
    authors = {
        owner.id: owner.name
        for owner in session.scalars(select(User).where(User.id.in_(owner_ids)))
    }
    return render(
        request,
        "library.html",
        resources=result,
        rediscovered=(
            suggestions(session, user, enterprise)
            if scope == "mine" and state == "inbox" and kind == "all" and not q
            else []
        ),
        scope=scope,
        kind=kind,
        state=state,
        q=q,
        counts=counts,
        authors=authors,
        editable=lambda item: can_edit(user, item, enterprise),
        notice=request.query_params.get("notice", ""),
    )


@router.get("/items/new", include_in_schema=False)
def new_item(
    request: Request,
    user: CurrentUser,
    session: DbSession,
    settings: AppSettings,
    kind: Literal["resource", "note", "idea", "task"] | None = None,
    project_id: UUID | None = None,
    source_id: UUID | None = None,
):
    preferences = request.state.preferences
    kind = kind or preferences.new_kind
    source = (
        get_item(session, user, source_id, settings.edition == "enterprise") if source_id else None
    )
    if source:
        kind = "task"
        if source.owner_id == user.id and source.project_entry:
            project_id = source.project_entry.project_id
    visibility = "private"
    if project_id:
        project = get_project(
            session, user, project_id, settings.edition == "enterprise", edit=True
        )
        visibility = project.visibility
    return render(
        request,
        "item_form.html",
        projects=project_choices(session, user, settings),
        form={
            "kind": kind,
            "source_item_id": str(source.id) if source else "",
            "title": f"Попробовать: {source.title}"[:300] if source else "",
            "estimated_minutes": preferences.new_minutes,
            "priority": preferences.new_priority,
            "activity": preferences.new_activity,
            "project_id": str(project_id) if project_id else "",
            "visibility": visibility,
        },
        item=None,
    )


@router.get("/items/{item_id}", include_in_schema=False)
@router.get("/items/{item_id}/panel", include_in_schema=False)
def detail(
    request: Request, item_id: UUID, session: DbSession, user: CurrentUser, settings: AppSettings
):
    item = get_item(session, user, item_id, settings.edition == "enterprise")
    from busyer.modules.revisits.service import mark_opened

    mark_opened(session, user, item)
    author = session.get(User, item.owner_id)
    project = None
    if item.project_entry:
        try:
            project = get_project(
                session, user, item.project_entry.project_id, settings.edition == "enterprise"
            )
        except DomainError as error:
            if error.status_code != 404:
                raise
    from busyer.modules.library.relations import related_items

    source, related_tasks = related_items(session, user, item, settings.edition == "enterprise")
    from busyer.modules.focus.views import focus_context

    work = focus_context(session, user, item, settings.edition == "enterprise")
    is_panel = request.url.path.endswith("/panel")
    response = render(
        request,
        "item_panel.html" if is_panel else "item_detail.html",
        item=item,
        author=author,
        source_item=source,
        related_tasks=related_tasks,
        work_note=work["work_note"],
        checklist=work["checklist"],
        work_form=work["work_form"],
        work_history=work["work_history"],
        project=project,
        editable=can_edit(user, item, settings.edition == "enterprise"),
    )
    if is_panel:
        response.headers["X-Busyer-Panel"] = "item"
    return response


@router.get("/items/{item_id}/edit", include_in_schema=False)
def edit_item(
    request: Request, item_id: UUID, session: DbSession, user: CurrentUser, settings: AppSettings
):
    item = get_item(session, user, item_id, settings.edition == "enterprise", edit=True)
    return render(
        request,
        "item_form.html",
        form=item_values(item),
        item=item,
        projects=project_choices(session, user, settings, item.owner_id),
    )


def parse_item_form(data: dict) -> ItemWrite:
    values = {
        key: value for key, value in data.items() if key not in {"csrf_token", "expected_version"}
    }
    for key in ("url", "due_date", "project_id", "source_item_id"):
        if not values.get(key):
            values[key] = None
    return ItemWrite(**values)


def editor_response(request, session, user, settings, data, item, panel=False, **context):
    response = render(
        request,
        "item_panel_edit.html" if panel else "item_form.html",
        form=data,
        item=item,
        panel_editor=panel,
        projects=project_choices(session, user, settings, item.owner_id if item else None),
        **context,
    )
    if panel:
        response.headers["X-Busyer-Panel"] = "item"
    return response


@router.get("/items/{item_id}/panel/edit", include_in_schema=False)
def edit_panel(
    request: Request,
    item_id: UUID,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
):
    item = get_item(session, user, item_id, settings.edition == "enterprise", edit=True)
    return editor_response(request, session, user, settings, item_values(item), item, panel=True)


def save_form(request, session, user, settings, data, tasks, item=None, panel=False):
    validate_csrf(request, data.get("csrf_token", ""))
    try:
        with session.begin_nested():
            if (
                item
                and data.get("expected_version")
                and data["expected_version"] != item.updated_at.isoformat()
            ):
                raise DomainError(
                    "Запись уже изменилась. Проверь текст перед повторным сохранением.", 409
                )
            result = write_item(
                session, user, parse_item_form(data), settings.edition == "enterprise", item
            )
    except (ValidationError, DomainError) as error:
        message = validation_message(error) if isinstance(error, ValidationError) else error.message
        return editor_response(
            request,
            session,
            user,
            settings,
            data,
            item,
            panel=panel,
            error=message,
            status_code=409 if isinstance(error, DomainError) and error.status_code == 409 else 422,
        )
    except SQLAlchemyError:
        session.rollback()
        return render(
            request,
            "item_form.html",
            form=data,
            item=item,
            projects=[],
            error="База недоступна. Введённый текст остался в форме.",
            status_code=503,
        )
    schedule_preview(tasks, settings, result)
    if panel:
        return {"item_url": f"/items/{result.item.id}"}
    notice = "updated" if item else ("saved" if result.created else "exists")
    draft = (
        str(item.id)
        if item
        else (f"source-{data['source_item_id']}" if data.get("source_item_id") else "new")
    )
    return RedirectResponse(f"/items/{result.item.id}?notice={notice}&saved_draft={draft}", 303)


@router.post("/items", include_in_schema=False)
def create_item_form(
    request: Request,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
    data: FormData,
    tasks: BackgroundTasks,
):
    return save_form(request, session, user, settings, data, tasks)


@router.post("/items/{item_id}", include_in_schema=False)
@router.post("/items/{item_id}/panel", include_in_schema=False)
def update_item_form(
    request: Request,
    item_id: UUID,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
    data: FormData,
    tasks: BackgroundTasks,
):
    item = get_item(session, user, item_id, settings.edition == "enterprise", edit=True)
    return save_form(
        request,
        session,
        user,
        settings,
        data,
        tasks,
        item,
        panel=request.url.path.endswith("/panel"),
    )


@router.post("/items/{item_id}/state", include_in_schema=False)
def set_item_state(
    request: Request,
    item_id: UUID,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
    data: FormData,
):
    validate_csrf(request, data.get("csrf_token", ""))
    item = get_item(session, user, item_id, settings.edition == "enterprise", edit=True)
    undo_token = None
    if data.get("state") == "archived":
        undo_token = archive_with_undo(session, user, item, settings.edition == "enterprise")
    else:
        change_state(session, user, item, data.get("state", ""), settings.edition == "enterprise")
    if "application/json" in request.headers.get("accept", ""):
        return {"item_url": f"/items/{item.id}", "state": item.state, "undo_token": undo_token}
    target = "/revisit" if data.get("return_to") == "/revisit" else "/?notice=updated"
    return RedirectResponse(target, 303)


@router.post("/items/actions/undo-archive", include_in_schema=False)
def undo_item_archive(
    request: Request,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
    data: FormData,
):
    validate_csrf(request, data.get("csrf_token", ""))
    item = undo_archive(session, user, data.get("token", ""), settings.edition == "enterprise")
    return {"item_url": f"/items/{item.id}", "state": item.state}


@router.get("/api/v1/items", tags=["items"], response_model=ItemList)
def items_api(
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
    scope: Scope = "mine",
    kind: KindFilter = "all",
    state: StateFilter = "inbox",
    q: str = Query(default="", max_length=200),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=100),
):
    result = search_items(
        session,
        user,
        enterprise=settings.edition == "enterprise",
        scope=scope,
        kind=kind,
        state=state,
        q=q,
        page=page,
        page_size=page_size,
    )
    return {
        "items": [item_to_schema(item) for item in result.items],
        "total": result.total,
        "page": result.page,
        "page_size": result.page_size,
    }


@router.post(
    "/api/v1/items",
    tags=["items"],
    response_model=ItemSaved,
    status_code=201,
    responses={200: {"model": ItemSaved}},
)
def create_item_api(
    data: ItemWrite,
    session: DbSession,
    user: ApiWriter,
    settings: AppSettings,
    tasks: BackgroundTasks,
):
    result = write_item(session, user, data, settings.edition == "enterprise")
    schedule_preview(tasks, settings, result)
    return JSONResponse(
        {"item": item_to_schema(result.item).model_dump(mode="json"), "created": result.created},
        status_code=201 if result.created else 200,
    )


@router.put("/api/v1/items/{item_id}", tags=["items"], response_model=ItemRead)
def update_item_api(
    item_id: UUID,
    data: ItemWrite,
    session: DbSession,
    user: ApiWriter,
    settings: AppSettings,
    tasks: BackgroundTasks,
):
    item = get_item(session, user, item_id, settings.edition == "enterprise", edit=True)
    result = write_item(session, user, data, settings.edition == "enterprise", item)
    schedule_preview(tasks, settings, result)
    return item_to_schema(result.item)


@router.post("/api/v1/items/{item_id}/state", tags=["items"])
def state_api(
    item_id: UUID, state: StateFilter, session: DbSession, user: ApiWriter, settings: AppSettings
):
    item = get_item(session, user, item_id, settings.edition == "enterprise", edit=True)
    change_state(session, user, item, state, settings.edition == "enterprise")
    return {"state": item.state}


@router.get("/api/v1/items/{item_id}", tags=["items"], response_model=ItemRead)
def read_item_api(item_id: UUID, session: DbSession, user: CurrentUser, settings: AppSettings):
    return item_to_schema(get_item(session, user, item_id, settings.edition == "enterprise"))
