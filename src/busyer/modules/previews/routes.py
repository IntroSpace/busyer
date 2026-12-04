from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Request
from fastapi.responses import RedirectResponse, Response

from busyer.core.errors import DomainError
from busyer.modules.library.service import get_item
from busyer.modules.previews.service import enrich_item
from busyer.web.dependencies import AppSettings, CurrentUser, DbSession, FormData
from busyer.web.views import validate_csrf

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
    tasks.add_task(enrich_item, settings.database_url, item.id, True)
    return RedirectResponse(f"/items/{item.id}", 303)
