"""Записи библиотеки: доступ, сохранение, поиск и смена состояния."""

from dataclasses import dataclass
from urllib.parse import unquote, urlsplit, urlunsplit
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from busyer.core.audit import record_event
from busyer.core.errors import DomainError, OwnerNotInitializedError
from busyer.modules.accounts.models import User
from busyer.modules.library.models import Item, Resource
from busyer.modules.library.schemas import (
    ItemRead,
    ItemWrite,
    ResourceCreate,
    ResourceRead,
)


@dataclass
class SaveResult:
    item: Item
    created: bool


@dataclass
class ResourcePage:
    items: list[Item]
    total: int
    page: int
    page_size: int


def normalize_url(url: str) -> str:
    """Убираем рекламные параметры, сохраняя значимые параметры и фрагмент."""
    parts = urlsplit(url)
    query = []
    for parameter in parts.query.split("&"):
        key = unquote(parameter.partition("=")[0]).lower()
        if parameter and not key.startswith("utm_") and key not in {"fbclid", "gclid"}:
            query.append(parameter)
    return urlunsplit(parts._replace(query="&".join(query)))


def find_resource(session: Session, owner_id: UUID, normalized_url: str) -> Item | None:
    return session.scalar(
        select(Item)
        .join(Resource)
        .options(joinedload(Item.resource))
        .where(Item.owner_id == owner_id, Resource.normalized_url == normalized_url)
    )


def save_resource(session: Session, owner_id: UUID, data: ResourceCreate) -> SaveResult:
    if session.get(User, owner_id) is None:
        raise OwnerNotInitializedError

    user = session.get(User, owner_id)
    return write_item(
        session,
        user,
        ItemWrite(kind="resource", url=data.url, title=data.title, note=data.note),
    )


def list_resources(
    session: Session, owner_id: UUID, page: int = 1, page_size: int = 12
) -> ResourcePage:
    total = (
        session.scalar(
            select(func.count(Item.id)).where(Item.owner_id == owner_id, Item.kind == "resource")
        )
        or 0
    )
    last_page = max(1, (total + page_size - 1) // page_size)
    page = min(page, last_page)
    items = list(
        session.scalars(
            select(Item)
            .where(Item.owner_id == owner_id, Item.kind == "resource")
            .options(joinedload(Item.resource))
            .order_by(Item.created_at.desc(), Item.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return ResourcePage(items=items, total=total, page=page, page_size=page_size)


def resource_to_schema(item: Item) -> ResourceRead:
    return ResourceRead(
        id=item.id,
        title=item.title,
        note=item.note,
        created_at=item.created_at,
        url=item.resource.url,
        domain=item.resource.domain,
    )


def get_resource_page(session: Session, item: Item, page_size: int) -> int:
    """После повтора ссылки открываем страницу с её первой записью."""
    newer_count = (
        session.scalar(
            select(func.count(Item.id)).where(
                Item.owner_id == item.owner_id,
                Item.kind == "resource",
                or_(
                    Item.created_at > item.created_at,
                    and_(Item.created_at == item.created_at, Item.id > item.id),
                ),
            )
        )
        or 0
    )
    return newer_count // page_size + 1


# Универсальные записи используют те же правила доступа, что и сохранённые ссылки.


def can_read(user: User, item: Item, enterprise: bool = False) -> bool:
    return item.owner_id == user.id or (
        enterprise and (item.visibility == "shared" or user.role == "admin")
    )


def can_edit(user: User, item: Item, enterprise: bool = False) -> bool:
    return item.owner_id == user.id or (enterprise and user.role == "admin")


def get_item(
    session: Session,
    user: User,
    item_id: UUID,
    enterprise: bool = False,
    edit: bool = False,
    *,
    lock: bool = False,
) -> Item:
    statement = select(Item).options(joinedload(Item.resource)).where(Item.id == item_id)
    if edit or lock:
        statement = statement.with_for_update(of=Item).execution_options(populate_existing=True)
    item = session.scalar(statement)
    if item is None or not can_read(user, item, enterprise):
        raise DomainError("Запись не найдена.", 404)
    if edit and not can_edit(user, item, enterprise):
        raise DomainError("Эту запись может изменить автор или администратор.", 403)
    return item


def write_item(
    session: Session,
    user: User,
    data: ItemWrite,
    enterprise: bool = False,
    item: Item | None = None,
) -> SaveResult:
    if data.visibility == "shared" and not enterprise:
        raise DomainError("Общие записи доступны в корпоративной версии.")
    if item and not can_edit(user, item, enterprise):
        raise DomainError("Недостаточно прав для изменения записи.", 403)
    if item and item.kind != data.kind:
        raise DomainError("Тип существующей записи менять нельзя. Создай новую запись.")
    owner_id = item.owner_id if item else user.id
    if data.kind == "resource":
        normalized = normalize_url(str(data.url))
        existing = find_resource(session, owner_id, normalized)
        if existing and (item is None or existing.id != item.id):
            if item:
                raise DomainError("У этого автора уже есть такая ссылка.", 409)
            return SaveResult(existing, False)
    created = item is None
    item = item or Item(owner_id=user.id, kind=data.kind)
    url = str(data.url) if data.url else ""
    parts = urlsplit(url)
    item.title = data.title or unquote((parts.hostname or "") + parts.path.rstrip("/"))[:300]
    item.note = data.note
    if not created and item.visibility == "shared" and data.visibility == "private":
        from sqlalchemy import delete

        from busyer.modules.planning.models import TimeBlock

        session.execute(
            delete(TimeBlock).where(
                TimeBlock.item_id == item.id,
                TimeBlock.owner_id != item.owner_id,
                TimeBlock.state == "planned",
            )
        )
    item.visibility = data.visibility
    item.estimated_minutes = data.estimated_minutes
    item.priority = data.priority
    item.activity = data.activity
    item.due_date = data.due_date
    if data.kind == "resource":
        if item.resource is None:
            item.resource = Resource(owner_id=owner_id)
        if item.resource.url != url:
            item.resource.page_title = None
            item.resource.description = ""
            item.resource.preview_image = None
            item.resource.preview_content_type = None
            item.resource.screenshot_image = None
            item.resource.screenshot_created_at = None
            item.resource.screenshot_checked_at = None
            item.resource.screenshot_error = None
            item.resource.metadata_checked_at = None
            item.resource.metadata_error = None
        item.resource.url = url
        item.resource.normalized_url = normalized
        item.resource.domain = parts.hostname or ""
    try:
        with session.begin_nested():
            session.add(item)
            session.flush()
    except IntegrityError:
        if created and data.kind == "resource":
            existing = find_resource(session, owner_id, normalized)
            if existing:
                return SaveResult(existing, False)
        raise DomainError("Запись изменилась в другом запросе. Обнови страницу.", 409) from None
    from busyer.modules.projects.service import assign_project

    assign_project(session, user, item, data.project_id, enterprise)
    if data.source_item_id:
        from busyer.modules.library.relations import attach_source

        attach_source(session, user, item, data.source_item_id, enterprise)
    record_event(session, user.id, "item.created" if created else "item.updated", item.id)
    return SaveResult(item, created)


def visible_query(user: User, scope: str, enterprise: bool):
    if scope == "shared":
        if not enterprise:
            raise DomainError("Общее пространство недоступно.", 404)
        return select(Item).where(Item.visibility == "shared")
    if scope == "all":
        if not enterprise or user.role != "admin":
            raise DomainError("Нужны права администратора.", 403)
        return select(Item)
    return select(Item).where(Item.owner_id == user.id)


def search_items(
    session: Session,
    user: User,
    *,
    enterprise: bool = False,
    scope: str = "mine",
    kind: str = "all",
    state: str = "inbox",
    q: str = "",
    page: int = 1,
    page_size: int = 12,
) -> ResourcePage:
    statement = visible_query(user, scope, enterprise).where(Item.state == state)
    if kind != "all":
        statement = statement.where(Item.kind == kind)
    if q:
        statement = statement.where(
            or_(Item.title.icontains(q, autoescape=True), Item.note.icontains(q, autoescape=True))
        )
    total = session.scalar(select(func.count()).select_from(statement.subquery())) or 0
    page = max(1, min(page, max(1, (total + page_size - 1) // page_size)))
    items = list(
        session.scalars(
            statement.options(joinedload(Item.resource))
            .order_by(Item.priority.desc(), Item.created_at.desc(), Item.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return ResourcePage(items, total, page, page_size)


def change_state(
    session: Session, user: User, item: Item, state: str, enterprise: bool = False
) -> None:
    if not can_edit(user, item, enterprise):
        raise DomainError("Недостаточно прав для изменения записи.", 403)
    if state not in {"inbox", "done", "archived"}:
        raise DomainError("Неизвестное состояние записи.")
    # Запланированное время освобождается, завершённые сессии остаются в истории.
    if state in {"done", "archived"}:
        from sqlalchemy import delete

        from busyer.modules.planning.models import TimeBlock

        session.execute(
            delete(TimeBlock).where(TimeBlock.item_id == item.id, TimeBlock.state == "planned")
        )
    item.state = state
    record_event(session, user.id, f"item.{state}", item.id)


def item_to_schema(item: Item) -> ItemRead:
    return ItemRead(
        id=item.id,
        owner_id=item.owner_id,
        project_id=item.project_entry.project_id if item.project_entry else None,
        kind=item.kind,
        title=item.title,
        note=item.note,
        state=item.state,
        visibility=item.visibility,
        estimated_minutes=item.estimated_minutes,
        priority=item.priority,
        activity=item.activity,
        due_date=item.due_date,
        url=item.resource.url if item.resource else None,
        preview_description=item.resource.description if item.resource else None,
        screenshot_url=f"/items/{item.id}/screenshot"
        if item.resource and item.resource.screenshot_created_at
        else None,
        cover_url=f"/items/{item.id}/cover"
        if item.resource and item.resource.preview_content_type
        else None,
        created_at=item.created_at,
    )
