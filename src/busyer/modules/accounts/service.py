"""Учётные записи и непрозрачные серверные сессии. JWT и общий пароль не нужны."""

import hashlib
import secrets
from datetime import timedelta
from threading import BoundedSemaphore

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from busyer.core.audit import record_event
from busyer.core.errors import DomainError
from busyer.core.time import as_utc, utc_now
from busyer.modules.accounts.models import LoginSession, User
from busyer.modules.accounts.schemas import UserCreate

password_hasher = PasswordHasher()
_password_slots = BoundedSemaphore(2)
_dummy_hash = password_hasher.hash(secrets.token_urlsafe(24))


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def valid_password(encoded: str | None, password: str) -> bool:
    try:
        # Два одновременных Argon2-вызова ограничивают пиковую память процесса.
        with _password_slots:
            return password_hasher.verify(encoded or _dummy_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def create_user(session: Session, data: UserCreate, actor: User | None = None) -> User:
    user = User(
        username=data.username,
        name=data.name,
        role=data.role,
        timezone=data.timezone,
        password_hash=password_hasher.hash(data.password),
    )
    try:
        with session.begin_nested():
            session.add(user)
            session.flush()
    except IntegrityError:
        raise DomainError("Этот логин уже занят.", 409) from None
    record_event(session, actor.id if actor else user.id, "user.created", user.id)
    return user


def authenticate(session: Session, username: str, password: str) -> User | None:
    user = session.scalar(
        select(User).where(User.username == username.strip().lower()).with_for_update()
    )
    correct = valid_password(user.password_hash if user else None, password[:129])
    if user is None:
        return None
    now = utc_now()
    if not user.is_active or (user.locked_until and as_utc(user.locked_until) > now):
        return None
    if not correct:
        if user.locked_until:
            user.failed_logins = 0
            user.locked_until = None
        user.failed_logins += 1
        if user.failed_logins >= 5:
            user.locked_until = now + timedelta(minutes=5)
        return None
    user.failed_logins = 0
    user.locked_until = None
    if password_hasher.check_needs_rehash(user.password_hash):
        user.password_hash = password_hasher.hash(password)
    record_event(session, user.id, "user.login", user.id)
    return user


def open_session(session: Session, user: User, hours: int) -> tuple[str, LoginSession]:
    session.execute(delete(LoginSession).where(LoginSession.expires_at <= utc_now()))
    raw_token = secrets.token_urlsafe(32)
    login = LoginSession(
        token_hash=token_hash(raw_token),
        user_id=user.id,
        csrf_token=secrets.token_urlsafe(32),
        expires_at=utc_now() + timedelta(hours=hours),
    )
    session.add(login)
    return raw_token, login


def reset_password(session: Session, actor: User, user: User, password: str) -> None:
    if not 12 <= len(password) <= 128:
        raise DomainError("Пароль должен содержать от 12 до 128 символов.")
    user.password_hash = password_hasher.hash(password)
    user.failed_logins = 0
    user.locked_until = None
    session.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
    record_event(session, actor.id, "user.password_changed", user.id)
