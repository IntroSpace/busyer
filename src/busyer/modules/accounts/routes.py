from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import delete

from busyer.modules.accounts.models import LoginSession
from busyer.modules.accounts.service import (
    authenticate,
    open_session,
    reset_password,
    token_hash,
    valid_password,
)
from busyer.modules.capture.service import login_destination
from busyer.web.dependencies import AppSettings, CurrentUser, DbSession, FormData
from busyer.web.views import render, validate_csrf

router = APIRouter()


@router.get("/login", include_in_schema=False)
def login_page(request: Request):
    return render(
        request,
        "login.html",
        username="",
        next=login_destination(request.query_params.get("next", "")),
    )


@router.post("/login", include_in_schema=False)
def login(request: Request, session: DbSession, settings: AppSettings, data: FormData):
    validate_csrf(request, data.get("csrf_token", ""))
    username, password = data.get("username", ""), data.get("password", "")
    user = (
        authenticate(session, username[:40], password)
        if len(password) <= 128 and len(username) <= 40
        else None
    )
    if user is None:
        return render(
            request,
            "login.html",
            username=username[:40],
            next=login_destination(data.get("next", "")),
            error=(
                "Не удалось войти. Проверь логин и пароль. "
                "После нескольких попыток подожди 5 минут."
            ),
            status_code=401,
        )
    old_token = request.cookies.get("busyer_session", "")
    if old_token:
        session.execute(
            delete(LoginSession).where(LoginSession.token_hash == token_hash(old_token))
        )
    raw_token, login_session = open_session(session, user, settings.session_hours)
    response = RedirectResponse(login_destination(data.get("next", "")), 303)
    response.set_cookie(
        "busyer_session",
        raw_token,
        max_age=settings.session_hours * 3600,
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
    )
    response.set_cookie(
        "busyer_csrf",
        login_session.csrf_token,
        httponly=True,
        secure=settings.secure_cookies,
        samesite="strict",
    )
    return response


@router.post("/logout", include_in_schema=False)
def logout(request: Request, session: DbSession, user: CurrentUser, data: FormData):
    validate_csrf(request, data.get("csrf_token", ""))
    session.delete(request.state.login_session)
    response = RedirectResponse("/login", 303)
    response.delete_cookie("busyer_session")
    response.delete_cookie("busyer_csrf")
    return response


@router.get("/account", include_in_schema=False)
def account_page(request: Request, user: CurrentUser):
    return render(request, "account.html", active_page="account")


@router.post("/account/password", include_in_schema=False)
def password_change(request: Request, session: DbSession, user: CurrentUser, data: FormData):
    validate_csrf(request, data.get("csrf_token", ""))
    if not valid_password(user.password_hash, data.get("current_password", "")[:129]):
        return render(
            request,
            "account.html",
            active_page="account",
            error="Текущий пароль не подошёл.",
            status_code=422,
        )
    reset_password(session, user, user, data.get("password", ""))
    response = RedirectResponse("/login", 303)
    response.delete_cookie("busyer_session")
    return response
