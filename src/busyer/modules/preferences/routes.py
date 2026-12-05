"""Формы настроек: предварительный просмотр в браузере, сохранение на сервере."""

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse
from pydantic import ValidationError

from busyer.core.errors import DomainError
from busyer.modules.preferences.schemas import GROUPS, NAVIGATION, Features, Preferences
from busyer.modules.preferences.service import save_features, save_preferences
from busyer.web.dependencies import AppSettings, CurrentUser, DbSession
from busyer.web.views import render, validate_csrf, validation_message

router = APIRouter()


def settings_page(request, *, form_values=None, **context):
    values = request.state.preferences.model_dump()
    if form_values:
        values.update(form_values)
    if set(values["nav_order"]) != set(NAVIGATION) or len(values["nav_order"]) != len(NAVIGATION):
        values["nav_order"] = list(NAVIGATION)
    return render(
        request,
        "settings.html",
        active_page="settings",
        preference_form=values,
        default_preferences=Preferences(),
        initial_section=context.pop("initial_section", "appearance"),
        preferences_version=context.pop("preferences_version", request.state.preferences_version),
        features_version=context.pop("features_version", request.state.features_version),
        navigation_choices=NAVIGATION,
        preference_groups=GROUPS,
        installation_settings=request.app.state.settings,
        **context,
    )


@router.get("/settings", include_in_schema=False)
def interface_settings(request: Request, user: CurrentUser):
    return settings_page(request, saved=request.query_params.get("saved") == "1")


@router.post("/settings/preferences", include_in_schema=False)
async def update_preferences(request: Request, user: CurrentUser, session: DbSession):
    form = await request.form()
    validate_csrf(request, form.get("csrf_token", ""))
    data = {}
    for key, field in Preferences.model_fields.items():
        if key == "nav_order":
            data[key] = form.getlist(key)
        elif key == "hidden_sections":
            data[key] = [key for key in NAVIGATION if key not in form.getlist("visible_sections")]
        elif field.annotation is bool:
            data[key] = key in form
        else:
            data[key] = form.get(key, "")
    try:
        values = Preferences.model_validate(data)
        version = int(form.get("expected_version", "-1"))
    except (ValidationError, ValueError) as error:
        # Сохраняем заполненный документ даже при ошибке числа или порядка меню.
        return settings_page(
            request,
            form_values=data,
            error=validation_message(error)
            if isinstance(error, ValidationError)
            else "Неверная версия настроек.",
            status_code=422,
            preferences_error=True,
            initial_section=safe_section(form.get("section")),
        )
    try:
        save_preferences(session, user, values, version)
    except DomainError as error:
        return settings_page(
            request,
            form_values=values.model_dump(),
            error=error.message,
            preferences_version=version,
            initial_section=safe_section(form.get("section")),
            status_code=error.status_code,
            preferences_error=True,
        )
    return RedirectResponse("/settings?saved=1#" + safe_section(form.get("section")), 303)


def safe_section(value) -> str:
    return value if value in GROUPS else "appearance"


@router.post("/settings/features", include_in_schema=False)
async def update_features(
    request: Request,
    user: CurrentUser,
    session: DbSession,
    settings: AppSettings,
):
    form = await request.form()
    validate_csrf(request, form.get("csrf_token", ""))
    values = Features(previews="previews" in form, revisits="revisits" in form)
    if not request.app.state.settings.fetch_metadata:
        values.previews = request.state.features.previews
    try:
        version = int(form.get("expected_version", "-1"))
        save_features(session, user, values, version, settings.edition)
    except (DomainError, ValueError) as error:
        message = error.message if isinstance(error, DomainError) else "Неверная версия настроек."
        code = error.status_code if isinstance(error, DomainError) else 422
        return settings_page(
            request,
            features_form=values,
            error=message,
            status_code=code,
            features_version=form.get("expected_version", "-1"),
            initial_section="features",
            features_error=True,
        )
    return RedirectResponse("/settings?saved=1#features", 303)
