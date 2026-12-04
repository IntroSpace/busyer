from uuid import UUID

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from sqlalchemy import select

from busyer.core.audit import AuditEvent
from busyer.core.errors import DomainError
from busyer.modules.accounts.models import User
from busyer.modules.accounts.schemas import UserCreate
from busyer.modules.accounts.service import create_user, reset_password
from busyer.modules.administration.service import update_user
from busyer.web.dependencies import AdminUser, DbSession, FormData
from busyer.web.views import render, validate_csrf, validation_message

router = APIRouter(prefix="/admin")


def admin_view(request, session, **context):
    users = list(
        session.scalars(select(User).where(User.username.is_not(None)).order_by(User.created_at))
    )
    events = list(
        session.scalars(select(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(30))
    )
    return render(
        request,
        "admin.html",
        active_page="admin",
        users=users,
        events=events,
        names={user.id: user.name for user in users},
        **context,
    )


@router.get("", include_in_schema=False)
def admin(request: Request, session: DbSession, user: AdminUser):
    return admin_view(request, session)


@router.post("/users", include_in_schema=False)
def add_user(request: Request, session: DbSession, user: AdminUser, data: FormData):
    validate_csrf(request, data.get("csrf_token", ""))
    try:
        payload = UserCreate(**{key: value for key, value in data.items() if key != "csrf_token"})
        create_user(session, payload, user)
    except (ValidationError, DomainError) as error:
        message = validation_message(error) if isinstance(error, ValidationError) else error.message
        return admin_view(
            request,
            session,
            error=message,
            form={key: value for key, value in data.items() if key != "password"},
            status_code=422,
        )
    return RedirectResponse("/admin?notice=created", 303)


@router.post("/users/{user_id}", include_in_schema=False)
def edit_user(request: Request, user_id: UUID, session: DbSession, user: AdminUser, data: FormData):
    validate_csrf(request, data.get("csrf_token", ""))
    update_user(
        session,
        user,
        user_id,
        name=data.get("name", ""),
        role=data.get("role", ""),
        is_active=data.get("is_active") == "on",
    )
    return RedirectResponse("/admin?notice=updated", 303)


@router.post("/users/{user_id}/password", include_in_schema=False)
def admin_password_reset(
    request: Request, user_id: UUID, session: DbSession, user: AdminUser, data: FormData
):
    validate_csrf(request, data.get("csrf_token", ""))
    target = session.get(User, user_id)
    if target is None or target.username is None:
        raise DomainError("Пользователь не найден.", 404)
    reset_password(session, user, target, data.get("password", ""))
    return RedirectResponse("/admin?notice=updated", 303)
