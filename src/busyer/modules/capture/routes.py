from fastapi import APIRouter, BackgroundTasks, Request
from fastapi.responses import RedirectResponse
from pydantic import ValidationError

from busyer.core.errors import AuthenticationRequired, DomainError
from busyer.modules.capture.service import bookmarklet
from busyer.modules.library.schemas import ItemWrite
from busyer.modules.library.service import write_item
from busyer.modules.previews.service import schedule_preview
from busyer.web.dependencies import (
    AppSettings,
    CurrentUser,
    DbSession,
    FormData,
    get_current_user,
)
from busyer.web.views import render, validate_csrf, validation_message

router = APIRouter()


@router.get("/capture/setup", include_in_schema=False)
def setup(request: Request, user: CurrentUser):
    return render(
        request,
        "capture_setup.html",
        active_page="capture",
        bookmarklet=bookmarklet(str(request.base_url)),
    )


@router.get("/capture", include_in_schema=False)
def capture_page(request: Request, session: DbSession, settings: AppSettings):
    try:
        get_current_user(request, session, settings)
    except AuthenticationRequired:
        return render(request, "capture.html", user=None)
    return render(request, "capture.html", active_page="capture", form={})


@router.post("/capture", include_in_schema=False)
def capture_form(
    request: Request,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
    data: FormData,
    tasks: BackgroundTasks,
):
    validate_csrf(request, data.get("csrf_token", ""))
    try:
        with session.begin_nested():
            result = write_item(
                session,
                user,
                ItemWrite(
                    kind="resource",
                    url=data.get("url"),
                    title=data.get("title", ""),
                    note=data.get("note", ""),
                    estimated_minutes=data.get("estimated_minutes", 25),
                ),
                settings.edition == "enterprise",
            )
    except (ValidationError, DomainError) as error:
        return render(
            request,
            "capture.html",
            active_page="capture",
            form=data,
            error=validation_message(error)
            if isinstance(error, ValidationError)
            else error.message,
            status_code=422,
        )
    schedule_preview(tasks, settings, result)
    response = RedirectResponse(
        f"/items/{result.item.id}?capture=saved&notice={'saved' if result.created else 'exists'}",
        303,
    )
    return response
