from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, field_validator


class WindowCreate(BaseModel):
    starts_at: datetime
    ends_at: datetime

    @field_validator("starts_at", "ends_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("Укажи часовой пояс в дате")
        return value


class BookingCreate(BaseModel):
    window_id: UUID
    item_id: UUID
