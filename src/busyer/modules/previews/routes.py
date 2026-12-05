from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Request
from fastapi.responses import RedirectResponse, Response

from busyer.core.errors import DomainError
from busyer.core.time import as_utc
from busyer.modules.library.service import get_item
from busyer.modules.previews.service import enrich_item
from busyer.web.dependencies import AppSettings, CurrentUser, DbSession, FormData
from busyer.web.views import format_date, validate_csrf

router = APIRouter()


@router.get("/items/{item_id}/cover", include_in_schema=False)
def cover(item_id: UUID, session: DbSession, user: CurrentUser, settings: AppSettings):
    item = get_item(session, user, item_id, settings.edition == "enterprise")
    if not item.resource or not item.resource.preview_image:
        raise DomainError("Обложка не найдена.", 404)
    return Response(
        item.resource.preview_image,
        media_type=item.resource.preview_content_type,
        headers={"Cache-Control": "private, no-store"},
    )


@router.get("/items/{item_id}/screenshot", include_in_schema=False)
def screenshot(item_id: UUID, session: DbSession, user: CurrentUser, settings: AppSettings):
    item = get_item(session, user, item_id, settings.edition == "enterprise")
    if not item.resource or not item.resource.screenshot_image:
        raise DomainError("Снимок ещё не готов.", 404)
    return Response(
        item.resource.screenshot_image,
        media_type="image/jpeg",
        headers={"Cache-Control": "private, no-store"},
    )


@router.get("/items/{item_id}/preview-status", include_in_schema=False)
def preview_status(item_id: UUID, session: DbSession, user: CurrentUser, settings: AppSettings):
    item = get_item(session, user, item_id, settings.edition == "enterprise")
    resource = item.resource
    details = {}
    if resource and resource.screenshot_created_at:
        version = resource.screenshot_created_at.strftime("%Y%m%d%H%M%S%f")
        details = {
            "image_url": f"/items/{item.id}/screenshot?v={version}",
            "updated_label": format_date(resource.screenshot_created_at, user.timezone),
        }
    enabled = settings.fetch_metadata and settings.capture_screenshots
    if resource and enabled and resource.screenshot_checked_at and not resource.screenshot_error:
        if not resource.screenshot_created_at or as_utc(resource.screenshot_checked_at) > as_utc(
            resource.screenshot_created_at
        ):
            return {**details, "state": "pending"}
    if resource and resource.screenshot_error:
        return {**details, "state": "failed", "error": resource.screenshot_error}
    if resource and resource.screenshot_created_at:
        return {**details, "state": "ready"}
    if not resource or not enabled:
        return {"state": "disabled"}
    return {"state": "idle"}


@router.post("/items/{item_id}/preview", include_in_schema=False)
def refresh(
    request: Request,
    item_id: UUID,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
    data: FormData,
    tasks: BackgroundTasks,
):
    validate_csrf(request, data.get("csrf_token", ""))
    item = get_item(session, user, item_id, settings.edition == "enterprise", edit=True)
    if not settings.fetch_metadata or not item.resource:
        raise DomainError("Загрузка превью отключена или запись не является ссылкой.")
    tasks.add_task(enrich_item, settings.database_url, item.id, True, settings.capture_screenshots)
    if "application/json" in request.headers.get("accept", ""):
        return {"state": "pending"}
    return RedirectResponse(f"/items/{item.id}", 303)
