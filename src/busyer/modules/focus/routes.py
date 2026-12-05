from datetime import timedelta
from uuid import UUID

from fastapi import APIRouter, Query, Request
from fastapi.responses import RedirectResponse
from pydantic import ValidationError

from busyer.core.errors import DomainError
from busyer.core.time import as_utc, utc_now
from busyer.modules.focus import service
from busyer.modules.focus.schemas import Activity, AvailableChoice, WorkNoteWrite
from busyer.modules.focus.views import focus_context
from busyer.modules.library.models import Item
from busyer.modules.library.service import can_read, get_item
from busyer.modules.planning.models import TimeBlock
from busyer.modules.revisits.service import mark_opened
from busyer.web.dependencies import AppSettings, CurrentUser, DbSession, FormData
from busyer.web.views import render, validate_csrf, validation_message

router = APIRouter()


@router.get("/focus/{item_id}", include_in_schema=False)
def focus_page(
    request: Request,
    item_id: UUID,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
    booking_id: UUID | None = None,
):
    enterprise = settings.edition == "enterprise"
    item = get_item(session, user, item_id, enterprise)
    mark_opened(session, user, item)
    context = focus_context(session, user, item, enterprise)
    booking_future = False
    if booking_id:
        block = session.get(TimeBlock, booking_id)
        if block is None or block.owner_id != user.id or block.item_id != item.id:
            raise DomainError("Занятие в плане не найдено.", 404)
        booking_future = as_utc(block.starts_at) > utc_now() + timedelta(minutes=1)
    return render(
        request,
        "focus.html",
        active_page="focus",
        booking_id=booking_id,
        booking_future=booking_future,
        saved=request.query_params.get("saved") == "1",
        **context,
    )


@router.post("/focus/{item_id}/start", include_in_schema=False)
def start_focus(
    request: Request,
    item_id: UUID,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
    data: FormData,
):
    validate_csrf(request, data.get("csrf_token", ""))
    booking_id = data.get("booking_id")
    if booking_id:
        try:
            booking_id = UUID(booking_id)
        except ValueError:
            raise DomainError("Некорректное занятие в плане.") from None
    service.start_session(session, user, item_id, settings.edition == "enterprise", booking_id)
    return RedirectResponse(f"/focus/{item_id}", 303)


@router.post("/focus/leave", include_in_schema=False)
def leave_focus(request: Request, session: DbSession, user: CurrentUser, data: FormData):
    validate_csrf(request, data.get("csrf_token", ""))
    service.close_current_session(session, user)
    return RedirectResponse("/available", 303)


def note_result(request, session, user, settings, data, item_id, focus_id=None):
    validate_csrf(request, data.get("csrf_token", ""))
    enterprise = settings.edition == "enterprise"
    item = get_item(session, user, item_id, enterprise)
    try:
        with session.begin_nested():
            values = WorkNoteWrite(
                **{
                    key: data.get(key, "")
                    for key in ("body", "next_step", "position", "expected_version")
                },
                next_step_minutes=data.get("next_step_minutes") or None,
            )
            if focus_id:
                service.finish_session(
                    session,
                    user,
                    focus_id,
                    values,
                    enterprise,
                    complete_booking=data.get("complete_booking") == "yes",
                    complete_step=data.get("complete_step") == "yes",
                )
                note = service.work_note(session, user, item.id)
            else:
                note = service.save_note(session, user, item.id, values, enterprise)
    except (ValidationError, DomainError) as error:
        message = validation_message(error) if isinstance(error, ValidationError) else error.message
        context = focus_context(session, user, item, enterprise)
        context["work_form"] = data
        return render(
            request,
            "focus.html",
            active_page="focus",
            error=message,
            status_code=error.status_code if isinstance(error, DomainError) else 422,
            **context,
        )
    target = f"/items/{item.id}" if data.get("return_to") == "item" else f"/focus/{item.id}?saved=1"
    if focus_id:
        target = f"/items/{item.id}"
    if "application/json" in request.headers.get("accept", ""):
        return {
            "version": note.version if note else 0,
            "next_step": note.next_step if note else "",
            "next_step_minutes": note.next_step_minutes if note else None,
            "position": note.position if note else "",
            "redirect_url": target,
        }
    return RedirectResponse(target, 303)


@router.post("/items/{item_id}/work-note", include_in_schema=False)
def save_work_note(
    request: Request,
    item_id: UUID,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
    data: FormData,
):
    return note_result(request, session, user, settings, data, item_id)


@router.post("/focus/sessions/{focus_id}/finish", include_in_schema=False)
def finish_focus(
    request: Request,
    focus_id: UUID,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
    data: FormData,
):
    focus = session.get(service.FocusSession, focus_id)
    if focus is None or focus.user_id != user.id:
        raise DomainError("Занятие не найдено.", 404)
    return note_result(request, session, user, settings, data, focus.item_id, focus.id)


@router.get("/available", include_in_schema=False)
def available_page(
    request: Request,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
    minutes: int = Query(default=25, ge=10, le=480),
    activity: Activity = "all",
):
    from busyer.modules.focus.choices import available_choices

    items = available_choices(session, user, settings.edition == "enterprise", minutes, activity)
    active = service.current_session(session, user)
    unavailable_session = False
    if active:
        active_item = session.get(Item, active.item_id)
        if not active_item or not can_read(user, active_item, settings.edition == "enterprise"):
            active = None
            unavailable_session = True
    return render(
        request,
        "available.html",
        active_page="available",
        minutes=minutes,
        activity=activity,
        choices=items,
        active_session=active,
        unavailable_session=unavailable_session,
    )


@router.post("/available/{item_id}/start", include_in_schema=False)
def available_start(
    request: Request,
    item_id: UUID,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
    data: FormData,
):

    from busyer.modules.focus.availability import start_now

    validate_csrf(request, data.get("csrf_token", ""))
    values = AvailableChoice(
        minutes=data.get("minutes"),
        activity=data.get("activity", "all"),
        step_version=data.get("step_version") or None,
    )
    with session.begin_nested():
        start_now(
            session,
            user,
            item_id,
            values.minutes,
            values.activity,
            settings.edition == "enterprise",
            step_version=values.step_version,
        )
    return RedirectResponse(f"/focus/{item_id}", 303)
