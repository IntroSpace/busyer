from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ChecklistChange(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    operation: Literal["add", "toggle", "rename", "remove"]
    expected_version: int = Field(ge=0)
    entry_id: UUID | None = None
    title: str = Field(default="", max_length=200)
    done: bool = False

    @model_validator(mode="after")
    def validate_action(self):
        if self.operation in {"add", "rename"} and not self.title:
            raise ValueError("Добавь название шага")
        if self.operation != "add" and self.entry_id is None:
            raise ValueError("Не выбран шаг")
        return self
