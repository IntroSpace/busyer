from datetime import date, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select

from busyer.core.time import as_utc, local_datetime, utc_now
from busyer.modules.library.service import can_read, get_item
from busyer.modules.planning.models import AvailabilityWindow
from busyer.modules.planning.schemas import BookingCreate, WindowCreate
from busyer.modules.planning.service import (
    add_window,
    book_item,
    candidates,
    change_block,
    fill_window,
    free_gaps,
    remove_window,
    window_blocks,
)
from busyer.web.dependencies import (
    ApiWriter,
    AppSettings,
    CurrentUser,
    DbSession,
    FormData,
)
from busyer.web.views import render, validate_csrf

router = APIRouter()


@router.get("/plan", include_in_schema=False)
def plan(
    request: Request,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
    day: date | None = None,
    item: UUID | None = None,
):
    zone = ZoneInfo(user.timezone)
    day = day or utc_now().astimezone(zone).date()
    start = datetime.combine(day, time.min, tzinfo=zone)
    end = datetime.combine(day + timedelta(days=1), time.min, tzinfo=zone)
    windows = list(
        session.scalars(
            select(AvailabilityWindow)
            .where(
                AvailabilityWindow.owner_id == user.id,
                AvailabilityWindow.starts_at < as_utc(end),
                AvailabilityWindow.ends_at > as_utc(start),
            )
            .order_by(AvailabilityWindow.starts_at)
        )
    )
    selected_item = (
        get_item(session, user, item, settings.edition == "enterprise") if item else None
    )
    default_start = datetime.combine(day, time(18), tzinfo=zone)
    now = utc_now().astimezone(zone)
    if day == now.date():
        default_start = max(
            default_start, now.replace(second=0, microsecond=0) + timedelta(minutes=15)
        )
    default_end = default_start + timedelta(hours=1)
    entries = []
    free_minutes = planned_minutes = done_count = 0
    for window in windows:
        blocks = window_blocks(session, user, window)
        gaps = free_gaps(window, blocks)
        remaining = sum(int((finish - begin).total_seconds() // 60) for begin, finish in gaps)
        max_gap = max(
            (int((finish - begin).total_seconds() // 60) for begin, finish in gaps), default=0
        )
        free_minutes += remaining
        planned_minutes += sum(
            int((block.ends_at - block.starts_at).total_seconds() // 60) for block in blocks
        )
        done_count += sum(block.state == "done" for block in blocks)
        entries.append(
            {
                "window": window,
                "blocks": blocks,
                "free_minutes": remaining,
                "suggestions": candidates(
                    session, user, settings.edition == "enterprise", max_minutes=max_gap
                ),
            }
        )
    return render(
        request,
        "plan.html",
        active_page="plan",
        day=day,
        previous_day=day - timedelta(days=1),
        next_day=day + timedelta(days=1),
        selected_item=selected_item,
        default_start=default_start.strftime("%Y-%m-%dT%H:%M"),
        default_end=default_end.strftime("%Y-%m-%dT%H:%M"),
        entries=entries,
        free_minutes=free_minutes,
        planned_minutes=planned_minutes,
        done_count=done_count,
        readable=lambda item: can_read(user, item, settings.edition == "enterprise"),
    )


def back_to_plan(data: dict):
    try:
        day = date.fromisoformat(data.get("day", ""))
        query = f"day={day}"
        if data.get("selected_item"):
            try:
                query += f"&item={UUID(data['selected_item'])}"
            except ValueError:
                pass
        return RedirectResponse(f"/plan?{query}", 303)
    except ValueError:
        return RedirectResponse("/plan", 303)


@router.post("/plan/windows", include_in_schema=False)
def create_window_form(request: Request, session: DbSession, user: CurrentUser, data: FormData):
    validate_csrf(request, data.get("csrf_token", ""))
    add_window(
        session,
        user,
        WindowCreate(
            starts_at=local_datetime(data.get("starts_at", ""), user.timezone),
            ends_at=local_datetime(data.get("ends_at", ""), user.timezone),
        ),
    )
    return back_to_plan(data)


@router.post("/plan/windows/{window_id}/{action}", include_in_schema=False)
def window_action(
    request: Request,
    window_id: UUID,
    action: str,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
    data: FormData,
):
    validate_csrf(request, data.get("csrf_token", ""))
    if action == "fill":
        fill_window(session, user, window_id, settings.edition == "enterprise")
    elif action == "remove":
        remove_window(session, user, window_id)
    else:
        from busyer.core.errors import DomainError

        raise DomainError("Неизвестное действие.", 404)
    return back_to_plan(data)


@router.post("/plan/book", include_in_schema=False)
def book_form(
    request: Request, session: DbSession, user: CurrentUser, settings: AppSettings, data: FormData
):
    validate_csrf(request, data.get("csrf_token", ""))
    booking = BookingCreate(window_id=data.get("window_id"), item_id=data.get("item_id"))
    book_item(session, user, booking.window_id, booking.item_id, settings.edition == "enterprise")
    return back_to_plan(data)


@router.post("/plan/blocks/{block_id}/{action}", include_in_schema=False)
def block_action(
    request: Request,
    block_id: UUID,
    action: str,
    session: DbSession,
    user: CurrentUser,
    data: FormData,
):
    validate_csrf(request, data.get("csrf_token", ""))
    change_block(session, user, block_id, action)
    return back_to_plan(data)


@router.post("/api/v1/windows", tags=["planning"], status_code=201)
def create_window_api(data: WindowCreate, session: DbSession, user: ApiWriter):
    window = add_window(session, user, data)
    return {"id": window.id, "starts_at": window.starts_at, "ends_at": window.ends_at}


@router.post("/api/v1/bookings", tags=["planning"], status_code=201)
def create_booking_api(
    data: BookingCreate, session: DbSession, user: ApiWriter, settings: AppSettings
):
    block = book_item(session, user, data.window_id, data.item_id, settings.edition == "enterprise")
    return {
        "id": block.id,
        "item_id": block.item_id,
        "starts_at": block.starts_at,
        "ends_at": block.ends_at,
    }
