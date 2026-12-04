from uuid import UUID

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from sqlalchemy import select

from busyer.core.errors import DomainError
from busyer.modules.projects.models import ProjectProgress
from busyer.modules.projects.schemas import ProgressWrite, ProjectRead, ProjectWrite
from busyer.modules.projects.service import (
    archive_project as set_archived,
)
from busyer.modules.projects.service import (
    editable,
    entries,
    get_project,
    list_projects,
    set_progress,
    to_schema,
    write_project,
)
from busyer.web.dependencies import ApiWriter, AppSettings, CurrentUser, DbSession, FormData
from busyer.web.views import render, validate_csrf, validation_message

router = APIRouter()


@router.get("/projects", include_in_schema=False)
def projects_page(
    request: Request,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
    archived: bool = False,
):
    return render(
        request,
        "projects.html",
        active_page="projects",
        archived=archived,
        projects=list_projects(session, user, settings.edition == "enterprise", archived),
    )


@router.post("/projects", include_in_schema=False)
def create_project_form(
    request: Request, session: DbSession, user: CurrentUser, settings: AppSettings, data: FormData
):
    validate_csrf(request, data.get("csrf_token", ""))
    try:
        project = write_project(
            session, user, ProjectWrite(**data), settings.edition == "enterprise"
        )
    except (ValidationError, DomainError) as error:
        return render(
            request,
            "projects.html",
            active_page="projects",
            archived=False,
            projects=list_projects(session, user, settings.edition == "enterprise"),
            form=data,
            error=validation_message(error)
            if isinstance(error, ValidationError)
            else error.message,
            status_code=422,
        )
    return RedirectResponse(f"/projects/{project.id}", 303)


@router.get("/projects/{project_id}", include_in_schema=False)
def project_page(
    request: Request, project_id: UUID, session: DbSession, user: CurrentUser, settings: AppSettings
):
    enterprise = settings.edition == "enterprise"
    project = get_project(session, user, project_id, enterprise)
    rows = entries(session, user, project, enterprise)
    completed = set(
        session.scalars(
            select(ProjectProgress.item_id).where(
                ProjectProgress.project_id == project.id, ProjectProgress.user_id == user.id
            )
        )
    )
    done = sum(
        row.item_id in completed if project.visibility == "shared" else row.item.state == "done"
        for row in rows
    )
    return render(
        request,
        "project.html",
        active_page="projects",
        project=project,
        entries=rows,
        completed=completed,
        done=done,
        next_item=next(
            (
                row.item
                for row in rows
                if row.item.state == "inbox" and row.item_id not in completed
            ),
            None,
        ),
        editable=editable(user, project, enterprise),
    )


@router.post("/projects/{project_id}", include_in_schema=False)
def update_project_form(
    request: Request,
    project_id: UUID,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
    data: FormData,
):
    validate_csrf(request, data.get("csrf_token", ""))
    project = get_project(session, user, project_id, settings.edition == "enterprise", edit=True)
    write_project(
        session,
        user,
        ProjectWrite(
            title=data.get("title", ""),
            description=data.get("description", ""),
            visibility=project.visibility,
        ),
        settings.edition == "enterprise",
        project,
    )
    return RedirectResponse(f"/projects/{project.id}", 303)


@router.post("/projects/{project_id}/archive", include_in_schema=False)
def archive_project(
    request: Request,
    project_id: UUID,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
    data: FormData,
):
    validate_csrf(request, data.get("csrf_token", ""))
    project = get_project(session, user, project_id, settings.edition == "enterprise", edit=True)
    set_archived(
        session, user, project, data.get("archived") == "true", settings.edition == "enterprise"
    )
    return RedirectResponse("/projects", 303)


@router.post("/projects/{project_id}/progress/{item_id}", include_in_schema=False)
def progress_form(
    request: Request,
    project_id: UUID,
    item_id: UUID,
    session: DbSession,
    user: CurrentUser,
    settings: AppSettings,
    data: FormData,
):
    validate_csrf(request, data.get("csrf_token", ""))
    project = get_project(session, user, project_id, settings.edition == "enterprise")
    set_progress(
        session,
        user,
        project,
        item_id,
        data.get("done") == "true",
        settings.edition == "enterprise",
    )
    return RedirectResponse(f"/projects/{project.id}", 303)


@router.get("/api/v1/projects", response_model=list[ProjectRead], tags=["projects"])
def projects_api(session: DbSession, user: CurrentUser, settings: AppSettings):
    return [to_schema(p) for p in list_projects(session, user, settings.edition == "enterprise")]


@router.post("/api/v1/projects", response_model=ProjectRead, status_code=201, tags=["projects"])
def create_project_api(
    data: ProjectWrite, session: DbSession, user: ApiWriter, settings: AppSettings
):
    return to_schema(write_project(session, user, data, settings.edition == "enterprise"))


@router.put("/api/v1/projects/{project_id}/progress/{item_id}", tags=["projects"])
def progress_api(
    project_id: UUID,
    item_id: UUID,
    data: ProgressWrite,
    session: DbSession,
    user: ApiWriter,
    settings: AppSettings,
):
    project = get_project(session, user, project_id, settings.edition == "enterprise")
    set_progress(session, user, project, item_id, data.done, settings.edition == "enterprise")
    return {"done": data.done}
