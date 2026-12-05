from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, field_validator, model_validator


class ResourceCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    url: AnyHttpUrl = Field(max_length=2048)
    title: str = Field(default="", max_length=300)
    note: str = Field(default="", max_length=2000)

    @field_validator("url")
    @classmethod
    def reject_credentials(cls, value: AnyHttpUrl) -> AnyHttpUrl:
        if value.username is not None or value.password is not None:
            raise ValueError("Ссылка не должна содержать логин или пароль")
        return value


class ResourceRead(BaseModel):
    id: UUID
    title: str
    url: str
    domain: str
    note: str
    created_at: datetime


class ResourceList(BaseModel):
    items: list[ResourceRead]
    total: int
    page: int
    page_size: int


class ResourceSaved(BaseModel):
    resource: ResourceRead
    created: bool


__all__ = [
    "ItemWrite",
    "ItemRead",
    "ResourceCreate",
    "ResourceList",
    "ResourceRead",
    "ResourceSaved",
]
Kind = Literal["resource", "note", "idea", "task"]
State = Literal["inbox", "done", "archived"]
Visibility = Literal["private", "shared"]


class ItemWrite(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    kind: Kind = "task"
    title: str = Field(default="", max_length=300)
    note: str = Field(default="", max_length=20000)
    url: AnyHttpUrl | None = Field(default=None, max_length=2048)
    estimated_minutes: int = Field(default=25, ge=5, le=480)
    activity: Literal["auto", "read", "build", "organize"] = "auto"
    priority: int = Field(default=1, ge=0, le=2)
    project_id: UUID | None = None
    source_item_id: UUID | None = None
    due_date: date | None = None
    visibility: Visibility = "private"

    @model_validator(mode="after")
    def validate_content(self):
        if self.kind == "resource" and self.url is None:
            raise ValueError("Для ссылки нужен адрес с http:// или https://")
        if self.kind != "resource" and not self.title:
            raise ValueError("Добавь название записи")
        if self.url and (self.url.username is not None or self.url.password is not None):
            raise ValueError("Убери логин и пароль из адреса")
        if self.kind != "task":
            self.due_date = None
        return self


class ItemRead(BaseModel):
    id: UUID
    owner_id: UUID
    project_id: UUID | None
    kind: Kind
    title: str
    note: str
    state: State
    visibility: Visibility
    estimated_minutes: int
    activity: Literal["auto", "read", "build", "organize"] = "auto"
    priority: int
    due_date: date | None
    url: str | None
    preview_description: str | None = None
    cover_url: str | None = None
    screenshot_url: str | None = None
    created_at: datetime


class ItemList(BaseModel):
    items: list[ItemRead]
    total: int
    page: int
    page_size: int


class ItemSaved(BaseModel):
    item: ItemRead
    created: bool
