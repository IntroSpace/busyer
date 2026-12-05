from uuid import UUID

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse

from busyer.modules.checklists.schemas import ChecklistChange
from busyer.modules.checklists.service import change_checklist, get_checklist
from busyer.modules.library.service import can_edit, get_item
from busyer.web.dependencies import AppSettings, CurrentUser, DbSession, FormData
from busyer.web.views import render, validate_csrf

router = APIRouter()


def checklist_fragment(request, user, item, row, enterprise):
    response = render(
        request,
        "partials/checklist.html",
        item=item,
        checklist=row,
        editable=can_edit(user, item, enterprise),
    )
    response.headers["X-Busyer-Checklist"] = "1"
    return response


@router.get("/items/{item_id}/checklist", include_in_schema=False)
def checklist_page(
    request: Request, item_id: UUID, session: DbSession, user: CurrentUser, settings: AppSettings
):
    item = get_item(session, user, item_id, settings.edition == "enterprise")
    return checklist_fragment(
        request, user, item, get_checklist(session, item.id), settings.edition == "enterprise"
    )


@router.post("/items/{item_id}/checklist", include_in_schema=False)
def update_checklist(
    request: Request,
    item_id: UUID,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
    data: FormData,
):
    validate_csrf(request, data.get("csrf_token", ""))
    values = ChecklistChange(
        operation=data.get("operation"),
        expected_version=data.get("expected_version"),
        entry_id=data.get("entry_id") or None,
        title=data.get("title", ""),
        done=data.get("done") == "yes",
    )
    row = change_checklist(session, user, item_id, values, settings.edition == "enterprise")
    if "text/html+checklist" in request.headers.get("accept", ""):
        item = get_item(session, user, item_id, settings.edition == "enterprise")
        return checklist_fragment(request, user, item, row, settings.edition == "enterprise")
    return RedirectResponse(f"/items/{item_id}#checklist", 303)
