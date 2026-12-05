"""Настройки приложения. Локальные значения можно переопределить в .env."""

from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="BUSYER_", env_file=".env", extra="ignore")

    edition: Literal["personal", "enterprise"] = "personal"
    app_name: str = "Busyer"
    secure_cookies: bool = False
    session_hours: int = 72

    database_url: str = "postgresql+psycopg://busyer:busyer@127.0.0.1:55432/busyer"
    host: str = "127.0.0.1"
    port: int = 8040
    timezone: str = "Europe/Moscow"
    allowed_hosts: list[str] = ["127.0.0.1", "localhost", "[::1]"]
    # Технический владелец личной сборки. Его нет в пользовательском интерфейсе.
    owner_id: UUID = UUID("00000000-0000-0000-0000-000000000001")
    page_size: int = 12
    fetch_metadata: bool = True
    capture_screenshots: bool = True

    @model_validator(mode="after")
    def validate_edition(self):
        if self.edition == "enterprise" and not self.database_url.startswith("postgresql"):
            raise ValueError("Корпоративной сборке нужен PostgreSQL")
        if not 1 <= self.session_hours <= 720:
            raise ValueError("session_hours должен быть от 1 до 720")
        if "*" in self.allowed_hosts:
            raise ValueError("Укажи явные allowed_hosts вместо *")
        return self

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as error:
            raise ValueError("Укажи существующий часовой пояс, например Europe/Moscow") from error
        return value
