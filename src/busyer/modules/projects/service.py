"""Права проекта, состав подборок и независимый прогресс участников."""

from uuid import UUID

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session, joinedload

from busyer.core.audit import record_event
from busyer.core.errors import DomainError
from busyer.modules.accounts.models import User
from busyer.modules.library.models import Item
from busyer.modules.library.service import can_read
from busyer.modules.projects.models import Project, ProjectEntry, ProjectProgress
from busyer.modules.projects.schemas import ProjectRead, ProjectWrite


def editable(user: User, project: Project, enterprise: bool) -> bool:
    return project.owner_id == user.id or (enterprise and user.role == "admin")


def get_project(
    session: Session, user: User, project_id: UUID, enterprise: bool = False, edit: bool = False
) -> Project:
    project = session.get(Project, project_id)
    allowed = project and (
        editable(user, project, enterprise) or (enterprise and project.visibility == "shared")
    )
    if not allowed:
        raise DomainError("Проект не найден.", 404)
    if edit and not editable(user, project, enterprise):
        raise DomainError("Проект меняет автор или администратор.", 403)
    return project


def list_projects(
    session: Session, user: User, enterprise: bool = False, archived: bool = False
) -> list[Project]:
    access = Project.owner_id == user.id
    if enterprise:
        access = or_(access, Project.visibility == "shared", user.role == "admin")
    return list(
        session.scalars(
            select(Project)
            .where(access, Project.archived == archived)
            .order_by(Project.created_at.desc())
        )
    )


def write_project(
    session: Session,
    user: User,
    data: ProjectWrite,
    enterprise: bool = False,
    project: Project | None = None,
) -> Project:
    if data.visibility == "shared" and not enterprise:
        raise DomainError("Общие подборки доступны в Enterprise.")
    if project and not editable(user, project, enterprise):
        raise DomainError("Недостаточно прав.", 403)
    if project and project.visibility != data.visibility:
        raise DomainError("Доступ проекта после создания не меняется. Создай отдельный проект.")
    project = project or Project(owner_id=user.id, visibility=data.visibility)
    project.title, project.description = data.title, data.description
    session.add(project)
    session.flush()
    record_event(session, user.id, "project.saved", project.id)
    return project


def assign_project(
    session: Session, user: User, item: Item, project_id: UUID | None, enterprise: bool = False
) -> None:
    current = session.scalar(select(ProjectEntry).where(ProjectEntry.item_id == item.id))
    if current and current.project_id == project_id:
        project = get_project(session, user, project_id, enterprise, edit=True)
        if project.visibility == "shared" and item.visibility != "shared":
            raise DomainError("В общей подборке могут быть только общие записи.")
        return
    if current:
        get_project(session, user, current.project_id, enterprise, edit=True)
    project = None
    if project_id:
        project = get_project(session, user, project_id, enterprise, edit=True)
        if project.archived:
            raise DomainError("Сначала восстанови проект из архива.")
        if project.owner_id != item.owner_id:
            raise DomainError("Запись и проект должны принадлежать одному автору.")
        if project.visibility == "shared" and item.visibility != "shared":
            raise DomainError("В общей подборке могут быть только общие записи.")
    if current:
        session.execute(delete(ProjectProgress).where(ProjectProgress.item_id == item.id))
        session.delete(current)
        session.flush()
    if project:
        last = (
            session.scalar(
                select(func.max(ProjectEntry.position)).where(ProjectEntry.project_id == project.id)
            )
            or 0
        )
        session.add(
            ProjectEntry(
                project_id=project.id, item_id=item.id, owner_id=item.owner_id, position=last + 1
            )
        )
        session.flush()
    session.expire(item, ["project_entry"])


def entries(
    session: Session, user: User, project: Project, enterprise: bool = False
) -> list[ProjectEntry]:
    rows = session.scalars(
        select(ProjectEntry)
        .options(joinedload(ProjectEntry.item))
        .where(ProjectEntry.project_id == project.id)
        .order_by(ProjectEntry.position, ProjectEntry.item_id)
    )
    return [row for row in rows if can_read(user, row.item, enterprise)]


def set_progress(
    session: Session,
    user: User,
    project: Project,
    item_id: UUID,
    done: bool,
    enterprise: bool = False,
) -> None:
    if project.visibility != "shared" or not enterprise:
        raise DomainError("Личный прогресс доступен в общих подборках.")
    row = session.get(ProjectEntry, (project.id, item_id))
    if not row or not can_read(user, row.item, enterprise):
        raise DomainError("Материал не найден.", 404)
    # Та же блокировка, что у расписания: два клика не создадут две записи прогресса.
    from busyer.modules.planning.service import lock_busyer

    lock_busyer(session, user)
    key = (project.id, item_id, user.id)
    progress = session.get(ProjectProgress, key)
    if done:
        from busyer.modules.planning.models import TimeBlock

        session.execute(
            delete(TimeBlock).where(
                TimeBlock.owner_id == user.id,
                TimeBlock.item_id == item_id,
                TimeBlock.state == "planned",
            )
        )
    if done and progress is None:
        session.add(ProjectProgress(project_id=project.id, item_id=item_id, user_id=user.id))
    elif not done and progress:
        session.delete(progress)
    record_event(session, user.id, "project.progress", item_id)


def to_schema(project: Project) -> ProjectRead:
    return ProjectRead(
        id=project.id,
        owner_id=project.owner_id,
        title=project.title,
        description=project.description,
        visibility=project.visibility,
        archived=project.archived,
    )


def archive_project(
    session: Session, user: User, project: Project, archived: bool, enterprise: bool = False
) -> None:
    if not editable(user, project, enterprise):
        raise DomainError("Недостаточно прав.", 403)
    project.archived = archived
    record_event(
        session, user.id, "project.archived" if archived else "project.restored", project.id
    )
