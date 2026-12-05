from datetime import date, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse

from busyer.core.errors import DomainError
from busyer.core.time import utc_now
from busyer.modules.library.service import can_edit, get_item
from busyer.modules.revisits.service import snooze, suggestions
from busyer.web.dependencies import AppSettings, CurrentUser, DbSession, FormData
from busyer.web.views import render, validate_csrf

router = APIRouter()


@router.get("/revisit", include_in_schema=False)
def revisit_page(request: Request, session: DbSession, user: CurrentUser, settings: AppSettings):
    if not request.state.features.revisits:
        raise DomainError("Находки отключены в настройках установки.", 404)
    return render(
        request,
        "revisit.html",
        active_page="revisit",
        items=suggestions(session, user, settings.edition == "enterprise"),
        default_day=utc_now().astimezone(ZoneInfo(user.timezone)).date() + timedelta(days=7),
        editable=lambda item: can_edit(user, item, settings.edition == "enterprise"),
    )


@router.post("/revisit/{item_id}/snooze", include_in_schema=False)
def snooze_form(
    request: Request,
    item_id: UUID,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
    data: FormData,
):
    validate_csrf(request, data.get("csrf_token", ""))
    if not request.state.features.revisits:
        raise DomainError("Находки отключены в настройках установки.", 404)
    item = get_item(session, user, item_id, settings.edition == "enterprise")
    try:
        until = datetime.combine(
            date.fromisoformat(data.get("until", "")), time.min, ZoneInfo(user.timezone)
        )
    except ValueError:
        raise DomainError("Выбери дату возвращения.") from None
    snooze(session, user, item, until)
    return RedirectResponse("/revisit", 303)
