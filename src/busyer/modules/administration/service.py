from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from busyer.core.audit import record_event
from busyer.core.errors import DomainError
from busyer.modules.accounts.models import LoginSession, User


def update_user(
    session: Session, actor: User, user_id: UUID, *, name: str, role: str, is_active: bool
) -> None:
    if actor.role != "admin":
        raise DomainError("Нужны права администратора.", 403)
    # Берём блокировки в одном порядке, чтобы два администратора не отключили друг друга.
    users = list(
        session.scalars(
            select(User)
            .where(User.username.is_not(None))
            .order_by(User.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    )
    if not actor.is_active or actor.role != "admin":
        raise DomainError("Права администратора изменились. Войди снова.", 403)
    target = next((user for user in users if user.id == user_id), None)
    if target is None:
        raise DomainError("Пользователь не найден.", 404)
    if role not in {"admin", "member"} or not name.strip() or len(name.strip()) > 100:
        raise DomainError("Проверь имя и роль пользователя.")
    remaining = sum(
        user.is_active and user.role == "admin" and user.id != user_id for user in users
    )
    if (
        target.role == "admin"
        and target.is_active
        and (role != "admin" or not is_active)
        and not remaining
    ):
        raise DomainError("Нельзя отключить последнего активного администратора.", 409)
    target.name, target.role, target.is_active = name.strip(), role, is_active
    session.execute(delete(LoginSession).where(LoginSession.user_id == target.id))
    record_event(session, actor.id, "user.updated", target.id)
