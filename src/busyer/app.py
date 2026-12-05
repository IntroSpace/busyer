"""Сборка модульного монолита. Редакция выбирает HTTP-возможности, а не копию кода."""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker
from starlette.exceptions import HTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from busyer import __version__, models  # noqa: F401
from busyer.core.config import Settings
from busyer.core.database import create_db_engine
from busyer.core.errors import (
    AuthenticationRequired,
    DomainError,
    OwnerNotInitializedError,
)
from busyer.modules.accounts.routes import router as accounts_router
from busyer.modules.administration.routes import router as admin_router
from busyer.modules.capture.routes import router as capture_router
from busyer.modules.checklists.routes import router as checklists_router
from busyer.modules.focus.routes import router as focus_router
from busyer.modules.library.routes import router as library_router
from busyer.modules.planning.routes import router as planning_router
from busyer.modules.preferences.routes import router as preferences_router
from busyer.modules.previews.routes import router as previews_router
from busyer.modules.projects.routes import router as projects_router
from busyer.modules.revisits.routes import router as revisits_router
from busyer.web.commands import router as commands_router
from busyer.web.routes import router as system_router
from busyer.web.views import render, validation_message

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    engine = create_db_engine(settings.database_url)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        engine.dispose()

    app = FastAPI(title=settings.app_name, version=__version__, lifespan=lifespan)
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = sessionmaker(engine, expire_on_commit=False)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)
    app.mount(
        "/static", StaticFiles(directory=Path(__file__).parent / "web" / "static"), name="static"
    )
    app.include_router(system_router)
    app.include_router(commands_router)
    app.include_router(preferences_router)
    app.include_router(library_router)
    app.include_router(planning_router)
    app.include_router(focus_router)
    app.include_router(checklists_router)
    app.include_router(projects_router)
    app.include_router(revisits_router)
    app.include_router(previews_router)
    app.include_router(capture_router)
    if settings.edition == "enterprise":
        app.include_router(accounts_router)
        app.include_router(admin_router)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        if not request.url.path.startswith(("/docs", "/redoc")):
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; img-src 'self' data:; style-src 'self'; "
                "script-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
            )
        if not request.url.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(AuthenticationRequired)
    async def authentication_required(request: Request, error: Exception):
        if request.url.path.startswith("/api/"):
            return JSONResponse({"detail": "Нужно войти в аккаунт."}, 401)
        return RedirectResponse("/login", 303)

    @app.exception_handler(DomainError)
    @app.exception_handler(ValidationError)
    @app.exception_handler(HTTPException)
    async def user_error(request: Request, error: Exception):
        code = getattr(error, "status_code", 422)
        message = (
            validation_message(error)
            if isinstance(error, ValidationError)
            else getattr(error, "message", getattr(error, "detail", "Проверь введённые данные."))
        )
        if request.url.path.startswith("/api/"):
            return JSONResponse({"detail": message}, code)
        return render(request, "error.html", user=None, error=message, status_code=code)

    @app.exception_handler(SQLAlchemyError)
    @app.exception_handler(OwnerNotInitializedError)
    async def database_unavailable(request: Request, error: Exception):
        logger.warning("База недоступна или не подготовлена: %s", type(error).__name__)
        if request.url.path.startswith(("/api/", "/health")):
            return JSONResponse({"detail": "База недоступна или ещё не подготовлена."}, 503)
        return render(request, "unavailable.html", user=None, status_code=503)

    return app
