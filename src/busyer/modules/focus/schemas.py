from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class WorkNoteWrite(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    body: str = Field(default="", max_length=20000)
    next_step: str = Field(default="", max_length=2000)
    expected_version: int = Field(ge=0)


Activity = Literal["all", "read", "build", "organize"]


class AvailableChoice(BaseModel):
    minutes: int = Field(default=25, ge=10, le=480)
    activity: Activity = "all"
