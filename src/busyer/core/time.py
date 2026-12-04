from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from busyer.core.errors import DomainError


def utc_now() -> datetime:
    return datetime.now(UTC)


def as_utc(value: datetime) -> datetime:
    # SQLite возвращает naive datetime даже для timezone=True.
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def local_datetime(value: str, timezone: str) -> datetime:
    try:
        naive = datetime.fromisoformat(value)
        if naive.tzinfo is not None:
            raise ValueError
        zone = ZoneInfo(timezone)
        aware = naive.replace(tzinfo=zone)
        # Не принимаем несуществующее или неоднозначное время при переводе часов.
        if aware.astimezone(UTC).astimezone(zone).replace(tzinfo=None) != naive:
            raise ValueError
        if aware.utcoffset() != naive.replace(tzinfo=zone, fold=1).utcoffset():
            raise ValueError
        return aware.astimezone(UTC)
    except (ValueError, TypeError):
        raise DomainError("Проверь дату и время. Время должно однозначно существовать.") from None
