from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class WorkNoteWrite(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    body: str = Field(default="", max_length=20000)
    next_step: str = Field(default="", max_length=2000)
    position: str = Field(default="", max_length=200)
    next_step_minutes: int | None = Field(default=None, ge=5, le=480)
    expected_version: int = Field(ge=0)

    @model_validator(mode="after")
    def step_requires_text(self):
        if self.next_step_minutes is not None and not self.next_step:
            raise ValueError("Добавь текст маленького шага или убери его длительность")
        return self


Activity = Literal["all", "read", "build", "organize"]


class AvailableChoice(BaseModel):
    minutes: int = Field(default=25, ge=10, le=480)
    activity: Activity = "all"
    step_version: int | None = Field(default=None, ge=1)
