"""Проверка готовности приложения и API сохранённых ссылок."""

from typing import Annotated

from fastapi import APIRouter, Form, Query, Request
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import ValidationError
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError

from busyer.core.errors import OwnerNotInitializedError
from busyer.models import Item, User
from busyer.modules.library.schemas import ResourceCreate, ResourceList, ResourceSaved
from busyer.modules.library.service import (
    get_resource_page,
    list_resources,
    resource_to_schema,
    save_resource,
)
from busyer.web.dependencies import ApiWriter, AppSettings, CurrentUser, DbSession
from busyer.web.views import render, validate_csrf

router = APIRouter()


@router.get("/settings", include_in_schema=False)
def interface_settings(request: Request, user: CurrentUser):
    return render(request, "settings.html", active_page="settings")


@router.post("/resources", include_in_schema=False)
def create_resource_form(
    request: Request,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
    url: Annotated[str, Form()] = "",
    title: Annotated[str, Form()] = "",
    note: Annotated[str, Form()] = "",
    csrf_token: Annotated[str, Form()] = "",
):
    validate_csrf(request, csrf_token)
    form = {
        "kind": "resource",
        "url": url,
        "title": title,
        "note": note,
        "estimated_minutes": 25,
        "priority": 1,
    }
    try:
        data = ResourceCreate(url=url, title=title, note=note)
    except ValidationError:
        return render(
            request,
            "item_form.html",
            form=form,
            item=None,
            error="Проверь адрес и длину текста. Ссылка должна начинаться с http:// или https://.",
            status_code=422,
        )
    try:
        result = save_resource(session, user.id, data)
        page = get_resource_page(session, result.item, settings.page_size)
    except SQLAlchemyError:
        session.rollback()
        return render(
            request,
            "item_form.html",
            form=form,
            item=None,
            error="Не удалось сохранить. Введённый текст остался в форме.",
            status_code=503,
        )
    notice = "saved" if result.created else "exists"
    return RedirectResponse(
        f"/?page={page}&notice={notice}&saved={result.item.id}#item-{result.item.id}",
        303,
    )


@router.get("/api/v1/resources", response_model=ResourceList, tags=["resources"])
def resources_api(
    session: DbSession,
    user: CurrentUser,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=100),
):
    result = list_resources(session, user.id, page, page_size)
    return ResourceList(
        items=[resource_to_schema(item) for item in result.items],
        total=result.total,
        page=result.page,
        page_size=result.page_size,
    )


@router.post(
    "/api/v1/resources",
    tags=["resources"],
    response_model=ResourceSaved,
    status_code=201,
    responses={200: {"model": ResourceSaved}},
)
def create_resource_api(data: ResourceCreate, session: DbSession, user: ApiWriter):
    result = save_resource(session, user.id, data)
    return JSONResponse(
        status_code=201 if result.created else 200,
        content={
            "resource": resource_to_schema(result.item).model_dump(mode="json"),
            "created": result.created,
        },
    )


@router.get("/health", tags=["system"])
def health(session: DbSession, settings: AppSettings):
    session.execute(select(Item).limit(1))
    session.execute(text("SELECT 1"))
    if settings.edition == "personal" and session.get(User, settings.owner_id) is None:
        raise OwnerNotInitializedError
    return {"status": "ok", "edition": settings.edition}
