"""Граница HTTP: одна транзакция на запрос и единая проверка пользователя."""

from collections.abc import Iterator
from types import SimpleNamespace
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from busyer.core.config import Settings
from busyer.core.errors import (
    AuthenticationRequired,
    DomainError,
    OwnerNotInitializedError,
)
from busyer.core.time import as_utc, utc_now
from busyer.modules.accounts.models import LoginSession, User
from busyer.modules.accounts.service import token_hash


def get_session(request: Request) -> Iterator[Session]:
    with request.app.state.session_factory() as session, session.begin():
        yield session


DbSession = Annotated[Session, Depends(get_session, scope="function")]


def get_settings(request: Request, session: DbSession) -> Settings:
    from busyer.modules.preferences.service import get_features

    base = request.app.state.settings
    features, version = get_features(session)
    request.state.features = features
    request.state.features_version = version
    effective = base.model_copy(
        update={
            "fetch_metadata": base.fetch_metadata and features.previews,
            "capture_screenshots": base.capture_screenshots and features.previews,
        }
    )
    request.state.settings = effective
    return effective


AppSettings = Annotated[Settings, Depends(get_settings)]


def get_current_user(request: Request, session: DbSession, settings: AppSettings) -> User:
    if settings.edition == "personal":
        user = session.get(User, settings.owner_id)
        if user is None:
            raise OwnerNotInitializedError
    else:
        raw_token = request.cookies.get("busyer_session", "")
        login = session.get(LoginSession, token_hash(raw_token)) if raw_token else None
        user = session.get(User, login.user_id) if login else None
        if (
            login is None
            or as_utc(login.expires_at) <= utc_now()
            or user is None
            or not user.is_active
        ):
            raise AuthenticationRequired
        request.state.login_session = login
        request.state.csrf_token = login.csrf_token
    request.state.user = SimpleNamespace(
        id=user.id, name=user.name, username=user.username, role=user.role, timezone=user.timezone
    )
    from busyer.modules.preferences.service import get_preferences

    request.state.preferences, request.state.preferences_version = get_preferences(session, user.id)
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_admin(user: CurrentUser, settings: AppSettings) -> User:
    if settings.edition != "enterprise":
        raise DomainError("Страница недоступна.", 404)
    if user.role != "admin":
        raise DomainError("Нужны права администратора.", 403)
    return user


AdminUser = Annotated[User, Depends(get_admin)]


def get_api_writer(request: Request, user: CurrentUser, settings: AppSettings) -> User:
    if settings.edition == "enterprise":
        from busyer.web.views import validate_csrf

        validate_csrf(request, request.headers.get("X-CSRF-Token", ""))
    return user


ApiWriter = Annotated[User, Depends(get_api_writer)]


async def item_form_data(request: Request) -> dict:
    form = await request.form()
    return {key: value for key, value in form.items() if isinstance(value, str)}


FormData = Annotated[dict, Depends(item_form_data)]
